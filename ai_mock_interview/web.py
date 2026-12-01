"""FastAPI web application serving the AI Mock Interview frontend and REST API."""

from datetime import date
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai_client import AIClientError, GeminiInterviewClient
from .config import Settings, get_settings, save_env_value
from .db import Database, verify_password
from .services import InterviewService, ValidationError

STATIC_DIR = Path(__file__).resolve().parent / "static"
SESSION_COOKIE_NAME = "ai_mock_session"
EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=128)


class CreateInterviewRequest(BaseModel):
    jobPosition: str
    jobDesc: str
    jobExperience: str


class SubmitAnswerRequest(BaseModel):
    question: str
    correctAns: str = ""
    userAns: str


class CreateQuestionBankRequest(BaseModel):
    jobPosition: str
    jobDesc: str
    jobExperience: str = "0"
    typeQuestion: str
    company: str


class SelectCourseRequest(BaseModel):
    courseId: int


class QuizAnswerRequest(BaseModel):
    challengeId: int
    optionId: int


class NewsletterRequest(BaseModel):
    name: str
    email: str
    message: str


class UpdateSettingsRequest(BaseModel):
    geminiApiKey: Optional[str] = None
    userName: Optional[str] = Field(default=None, max_length=100)
    userEmail: Optional[str] = Field(default=None, max_length=200)


class AppState:
    """Holds initialized settings, database, and AI client."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.reload()

    def reload(self) -> None:
        self.db = Database(self.settings.db_path)
        self.ai = GeminiInterviewClient(
            api_key=self.settings.gemini_api_key,
            model=self.settings.gemini_model,
        )

    def service_for_user(self, user: Dict[str, Any]) -> InterviewService:
        return InterviewService(
            db=self.db,
            ai=self.ai,
            user_email=user["email"],
            user_name=user["name"],
        )


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 60 * 60,
        path="/",
    )


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """Factory creating the configured FastAPI application."""
    state = AppState(settings=settings)
    app = FastAPI(title="AI Mock Interview Platform", version="0.3.0")
    app.state.container = state

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def get_optional_user(request: Request) -> Optional[Dict[str, Any]]:
        token = request.cookies.get(SESSION_COOKIE_NAME, "")
        return state.db.get_user_by_session(token)

    def require_user(request: Request) -> Dict[str, Any]:
        user = get_optional_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
        return user

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health(request: Request) -> Dict[str, Any]:
        user = get_optional_user(request)
        stats = {"interviews": 0, "questionBanks": 0, "points": 0, "hearts": 5}
        if user:
            svc = state.service_for_user(user)
            progress = svc.get_quiz_progress()
            stats = {
                "interviews": len(svc.list_interviews()),
                "questionBanks": len(svc.list_question_banks()),
                "points": progress["points"],
                "hearts": progress["hearts"],
            }
        return {
            "status": "ok",
            "authenticated": bool(user),
            "user": user,
            "aiMode": "live" if state.ai.is_live else "offline-demo",
            "model": state.settings.gemini_model,
            "stats": stats,
        }

    # --- Authentication Endpoints ---

    @app.get("/api/auth/me")
    def auth_me(request: Request) -> Dict[str, Any]:
        user = get_optional_user(request)
        if not user:
            return {"authenticated": False, "user": None}
        return {"authenticated": True, "user": user}

    @app.post("/api/auth/signup", status_code=201)
    def signup(payload: SignupRequest, response: Response) -> Dict[str, Any]:
        name = payload.name.strip()
        email = payload.email.strip().lower()
        if not name:
            raise HTTPException(status_code=400, detail="Name is required.")
        if not EMAIL_REGEX.match(email):
            raise HTTPException(status_code=400, detail="Please enter a valid email address.")
        if len(payload.password) < 6:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

        try:
            user = state.db.create_user(name=name, email=email, password=payload.password)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc

        token = state.db.create_session(user["id"])
        _set_session_cookie(response, token)
        return {"authenticated": True, "user": user}

    @app.post("/api/auth/login")
    def login(payload: LoginRequest, response: Response) -> Dict[str, Any]:
        email = payload.email.strip().lower()
        user_row = state.db.get_user_by_email(email)
        if not user_row or not verify_password(payload.password, user_row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        token = state.db.create_session(user_row["id"])
        _set_session_cookie(response, token)
        return {
            "authenticated": True,
            "user": {
                "id": user_row["id"],
                "name": user_row["name"],
                "email": user_row["email"],
                "created_at": user_row["created_at"],
            },
        }

    @app.post("/api/auth/demo")
    def demo_login(response: Response) -> Dict[str, Any]:
        user_row = state.db.get_user_by_email("demo@ai-interview.local")
        if not user_row:
            raise HTTPException(status_code=500, detail="Demo account unavailable.")
        token = state.db.create_session(user_row["id"])
        _set_session_cookie(response, token)
        return {
            "authenticated": True,
            "user": {
                "id": user_row["id"],
                "name": user_row["name"],
                "email": user_row["email"],
                "created_at": user_row["created_at"],
            },
        }

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response) -> Dict[str, Any]:
        token = request.cookies.get(SESSION_COOKIE_NAME, "")
        state.db.delete_session(token)
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        return {"authenticated": False}

    # --- Settings ---

    @app.get("/api/settings")
    def read_settings(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        key = state.settings.gemini_api_key
        masked = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else ("configured" if key else "")
        return {
            "hasApiKey": state.settings.has_api_key,
            "maskedApiKey": masked,
            "geminiModel": state.settings.gemini_model,
            "userName": user["name"],
            "userEmail": user["email"],
        }

    @app.post("/api/settings")
    def update_settings(payload: UpdateSettingsRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        if payload.geminiApiKey is not None:
            save_env_value("GEMINI_API_KEY", payload.geminiApiKey.strip())
            state.settings = get_settings()
            state.reload()

        new_name = payload.userName.strip() if payload.userName else user["name"]
        new_email = payload.userEmail.strip().lower() if payload.userEmail else user["email"]
        if new_email and not EMAIL_REGEX.match(new_email):
            raise HTTPException(status_code=400, detail="Invalid email address.")
        if new_name != user["name"] or new_email != user["email"]:
            try:
                user = state.db.update_user_profile(user["id"], new_name, new_email)
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=409, detail="Email is already in use.") from exc

        key = state.settings.gemini_api_key
        masked = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else ("configured" if key else "")
        return {
            "hasApiKey": state.settings.has_api_key,
            "maskedApiKey": masked,
            "geminiModel": state.settings.gemini_model,
            "userName": user["name"],
            "userEmail": user["email"],
        }

    # --- Mock Interviews ---

    @app.get("/api/interviews")
    def list_interviews(request: Request) -> Any:
        user = require_user(request)
        return state.service_for_user(user).list_interviews()

    @app.post("/api/interviews", status_code=201)
    def create_interview(payload: CreateInterviewRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        try:
            mock_id, questions = state.service_for_user(user).create_interview(
                payload.jobPosition, payload.jobDesc, payload.jobExperience
            )
            return {"mockId": mock_id, "questions": questions}
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AIClientError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/interviews/{mock_id}")
    def get_interview(mock_id: str, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        svc = state.service_for_user(user)
        loaded = svc.get_interview_with_questions(mock_id)
        if not loaded or loaded[0]["created_by"] != user["email"]:
            raise HTTPException(status_code=404, detail="Interview not found")
        record, questions = loaded
        feedback = svc.get_feedback_report(mock_id)
        return {
            "interview": record,
            "questions": questions,
            "answers": feedback["answers"],
            "overallRating": feedback["overall_rating"],
        }

    @app.post("/api/interviews/{mock_id}/answer")
    def submit_answer(mock_id: str, payload: SubmitAnswerRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        record = state.db.get_interview(mock_id)
        if not record or record["created_by"] != user["email"]:
            raise HTTPException(status_code=404, detail="Interview not found")
        try:
            return state.service_for_user(user).submit_answer(
                mock_id=mock_id,
                question=payload.question,
                correct_ans=payload.correctAns,
                user_ans=payload.userAns,
            )
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AIClientError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/interviews/{mock_id}/feedback")
    def get_feedback(mock_id: str, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        report = state.service_for_user(user).get_feedback_report(mock_id)
        if not report["interview"] or report["interview"]["created_by"] != user["email"]:
            raise HTTPException(status_code=404, detail="Interview not found")
        return {
            "interview": report["interview"],
            "answers": report["answers"],
            "overallRating": report["overall_rating"],
        }

    # --- Question Bank (PYQ) ---

    @app.get("/api/questions")
    def list_question_banks(request: Request) -> Any:
        user = require_user(request)
        return state.service_for_user(user).list_question_banks()

    @app.post("/api/questions", status_code=201)
    def create_question_bank(payload: CreateQuestionBankRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        try:
            mock_id, questions = state.service_for_user(user).create_question_bank(
                payload.jobPosition,
                payload.jobDesc,
                payload.jobExperience,
                payload.typeQuestion,
                payload.company,
            )
            return {"mockId": mock_id, "questions": questions}
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AIClientError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/questions/{mock_id}")
    def get_question_bank(mock_id: str, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        loaded = state.service_for_user(user).get_question_bank(mock_id)
        if not loaded or loaded[0]["created_by"] != user["email"]:
            raise HTTPException(status_code=404, detail="Question bank not found")
        record, questions = loaded
        return {"questionSet": record, "questions": questions}

    # --- Tech Quiz (DuoGame) ---

    @app.get("/api/quiz")
    def get_quiz_state(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        svc = state.service_for_user(user)
        courses = svc.list_courses()
        progress = svc.get_quiz_progress()
        active_id = progress.get("active_course_id") or (courses[0]["id"] if courses else None)
        challenges = svc.get_course_challenges(active_id) if active_id else []
        sanitized_challenges = [
            {
                "id": c["id"],
                "question": c["question"],
                "lessonTitle": c["lesson_title"],
                "unitTitle": c["unit_title"],
                "options": [{"id": o["id"], "text": o["text"]} for o in c["options"]],
            }
            for c in challenges
        ]
        return {
            "progress": progress,
            "courses": courses,
            "challenges": sanitized_challenges,
        }

    @app.post("/api/quiz/select-course")
    def select_course(payload: SelectCourseRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        state.service_for_user(user).select_course(payload.courseId)
        return get_quiz_state(request)

    @app.post("/api/quiz/answer")
    def answer_quiz(payload: QuizAnswerRequest, request: Request) -> Dict[str, Any]:
        user = require_user(request)
        svc = state.service_for_user(user)
        progress = svc.get_quiz_progress()
        if progress["hearts"] <= 0:
            raise HTTPException(status_code=400, detail="Out of hearts. Refill hearts to continue.")
        courses = svc.list_courses()
        active_id = progress.get("active_course_id") or (courses[0]["id"] if courses else None)
        challenges = svc.get_course_challenges(active_id) if active_id else []
        target = next((c for c in challenges if c["id"] == payload.challengeId), None)
        if not target:
            raise HTTPException(status_code=404, detail="Challenge not found in active course")

        chosen = next((o for o in target["options"] if o["id"] == payload.optionId), None)
        if not chosen:
            raise HTTPException(status_code=400, detail="Invalid option selected")

        correct_option = next(o for o in target["options"] if o["correct"])
        updated = svc.record_quiz_answer(target["id"], chosen["correct"])
        return {
            "correct": chosen["correct"],
            "correctOptionText": correct_option["text"],
            "progress": updated,
        }

    @app.post("/api/quiz/refill")
    def refill_quiz_hearts(request: Request) -> Dict[str, Any]:
        user = require_user(request)
        return {"progress": state.service_for_user(user).refill_hearts()}

    @app.post("/api/newsletter")
    def submit_newsletter(payload: NewsletterRequest) -> Dict[str, Any]:
        name = payload.name.strip()[:100]
        email = payload.email.strip()[:200]
        message = payload.message.strip()[:2000]
        if not name or not email or not message:
            raise HTTPException(status_code=400, detail="All fields are required")
        if not EMAIL_REGEX.match(email):
            raise HTTPException(status_code=400, detail="Invalid email address")
        state.db.save_newsletter_message(name, email, message, date.today().isoformat())
        return {"success": True}

    return app


app = create_app()
