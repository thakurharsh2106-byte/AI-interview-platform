"""Business logic services for interviews, feedback, question banks, and tech quizzes."""

from datetime import date
import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from .ai_client import GeminiInterviewClient
from .db import Database


class ValidationError(ValueError):
    """Raised when user input fails validation."""


def sanitize_text(value: str, max_len: int = 500) -> str:
    """Mirror the Next.js API route sanitization: strip <>{}, trim, cap length."""
    cleaned = re.sub(r"[<>{}]", "", value).strip()
    return cleaned[:max_len]


class InterviewService:
    """Coordinates database storage and AI generation/evaluation."""

    def __init__(self, db: Database, ai: GeminiInterviewClient, user_email: str, user_name: str):
        self.db = db
        self.ai = ai
        self.user_email = user_email
        self.user_name = user_name

    # --- Mock Interviews ---

    def create_interview(
        self, job_position: str, job_desc: str, job_experience: str
    ) -> Tuple[str, List[Dict[str, str]]]:
        position = sanitize_text(job_position)
        description = sanitize_text(job_desc)
        experience_raw = sanitize_text(str(job_experience), max_len=10)

        if not position or not description or not experience_raw:
            raise ValidationError("All fields (job position, job description, experience) are required.")

        try:
            exp_num = int(experience_raw)
        except ValueError as exc:
            raise ValidationError("Years of experience must be a valid integer between 0 and 50.") from exc

        if exp_num < 0 or exp_num > 50:
            raise ValidationError("Years of experience must be between 0 and 50.")

        questions = self.ai.generate_interview_questions(position, description, str(exp_num))
        mock_id = str(uuid.uuid4())
        created_at = date.today().isoformat()

        self.db.insert_interview(
            mock_id=mock_id,
            json_mock_resp=json.dumps(questions, ensure_ascii=False),
            job_position=position,
            job_desc=description,
            job_experience=str(exp_num),
            created_by=self.user_email,
            created_at=created_at,
        )
        return mock_id, questions

    def list_interviews(self) -> List[Dict[str, Any]]:
        return self.db.list_interviews(self.user_email)

    def get_interview_with_questions(self, mock_id: str) -> Optional[Tuple[Dict[str, Any], List[Dict[str, str]]]]:
        record = self.db.get_interview(mock_id)
        if not record:
            return None
        questions = json.loads(record["json_mock_resp"])
        return record, questions

    def submit_answer(
        self, mock_id: str, question: str, correct_ans: str, user_ans: str
    ) -> Dict[str, Any]:
        cleaned_ans = user_ans.strip()
        if len(cleaned_ans) <= 10:
            raise ValidationError("Answer must be longer than 10 characters to be evaluated.")

        evaluation = self.ai.evaluate_answer(question, cleaned_ans, correct_ans)
        created_at = date.today().isoformat()

        self.db.insert_user_answer(
            mock_id_ref=mock_id,
            question=question,
            correct_ans=correct_ans,
            user_ans=cleaned_ans,
            feedback=evaluation["feedback"],
            rating=str(evaluation["rating"]),
            user_email=self.user_email,
            created_at=created_at,
        )
        return evaluation

    def get_feedback_report(self, mock_id: str) -> Dict[str, Any]:
        interview = self.db.get_interview(mock_id)
        answers = self.db.get_feedback_for_interview(mock_id)
        overall_rating = 0.0
        if answers:
            ratings = []
            for item in answers:
                try:
                    ratings.append(float(item["rating"]))
                except (TypeError, ValueError):
                    pass
            if ratings:
                overall_rating = round(sum(ratings) / len(ratings), 1)
        return {
            "interview": interview,
            "answers": answers,
            "overall_rating": overall_rating,
        }

    # --- Question Bank (PYQ) ---

    def create_question_bank(
        self,
        job_position: str,
        job_desc: str,
        job_experience: str,
        type_question: str,
        company: str,
    ) -> Tuple[str, List[Dict[str, str]]]:
        position = sanitize_text(job_position)
        description = sanitize_text(job_desc)
        q_type = sanitize_text(type_question)
        comp = sanitize_text(company)
        exp_raw = sanitize_text(str(job_experience), max_len=10) or "0"

        if not position or not description or not q_type or not comp:
            raise ValidationError("Job position, description, question type, and company are required.")

        try:
            exp_num = int(exp_raw)
        except ValueError as exc:
            raise ValidationError("Years of experience must be a valid integer between 0 and 50.") from exc

        if exp_num < 0 or exp_num > 50:
            raise ValidationError("Years of experience must be between 0 and 50.")

        questions = self.ai.generate_question_bank(
            position, description, str(exp_num), q_type, comp
        )
        mock_id = str(uuid.uuid4())
        created_at = date.today().isoformat()

        self.db.insert_question_set(
            mock_id=mock_id,
            mock_question_json_resp=json.dumps(questions, ensure_ascii=False),
            job_position=position,
            job_desc=description,
            job_experience=str(exp_num),
            type_question=q_type,
            company=comp,
            created_by=self.user_email,
            created_at=created_at,
        )
        return mock_id, questions

    def list_question_banks(self) -> List[Dict[str, Any]]:
        return self.db.list_question_sets(self.user_email)

    def get_question_bank(self, mock_id: str) -> Optional[Tuple[Dict[str, Any], List[Dict[str, str]]]]:
        record = self.db.get_question_set(mock_id)
        if not record:
            return None
        questions = json.loads(record["mock_question_json_resp"])
        return record, questions

    # --- Tech Quiz (DuoGame) ---

    def get_quiz_progress(self) -> Dict[str, Any]:
        return self.db.get_or_create_user_progress(self.user_email, self.user_name)

    def list_courses(self) -> List[Dict[str, Any]]:
        return self.db.list_courses()

    def select_course(self, course_id: int) -> Dict[str, Any]:
        return self.db.update_user_progress(self.user_email, active_course_id=course_id)

    def get_course_challenges(self, course_id: int) -> List[Dict[str, Any]]:
        return self.db.get_course_challenges(course_id)

    def record_quiz_answer(self, challenge_id: int, is_correct: bool) -> Dict[str, Any]:
        progress = self.get_quiz_progress()
        if is_correct:
            self.db.mark_challenge_completed(self.user_email, challenge_id)
            return self.db.update_user_progress(
                self.user_email, points=progress["points"] + 10
            )
        return self.db.update_user_progress(
            self.user_email, hearts=max(0, progress["hearts"] - 1)
        )

    def refill_hearts(self) -> Dict[str, Any]:
        return self.db.update_user_progress(self.user_email, hearts=5)
