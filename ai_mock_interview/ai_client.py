"""Gemini API client with automatic offline demo fallback."""

import json
import re
from typing import Any, Dict, List, Optional

import httpx


class AIClientError(Exception):
    """Raised when AI generation or response parsing fails."""


def _clean_json_text(raw: str) -> str:
    """Strip markdown code fences and whitespace from LLM JSON output."""
    text = re.sub(r"```json\s*", "", raw, flags=re.IGNORECASE)
    text = text.replace("```", "").strip()
    return text


def _parse_json_payload(raw: str) -> Any:
    cleaned = _clean_json_text(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try extracting the first JSON array or object if extra prose surrounded it
        match = re.search(r"(\[.*\]|\{.*\})", cleaned, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as exc:
                raise AIClientError(f"Failed to parse AI JSON response: {exc}") from exc
        raise AIClientError("Failed to parse AI JSON response.")


class GeminiInterviewClient:
    """Calls Gemini generateContent REST API or provides smart offline interview data."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str = "", model: str = "gemini-2.5-flash", timeout: float = 45.0):
        self.api_key = api_key.strip()
        self.model = model.strip() or "gemini-2.5-flash"
        self.timeout = timeout

    @property
    def is_live(self) -> bool:
        return bool(self.api_key)

    def _call_gemini(self, prompt: str) -> str:
        url = f"{self.BASE_URL}/{self.model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 1.0,
                "topP": 0.95,
                "topK": 64,
                "maxOutputTokens": 8192,
            },
        }
        try:
            response = httpx.post(
                url,
                params={"key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AIClientError(f"Gemini API request failed: {exc}") from exc

        data = response.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(part.get("text", "") for part in parts).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise AIClientError(f"Unexpected Gemini API response structure: {data}") from exc

    def generate_interview_questions(
        self, job_position: str, job_desc: str, job_experience: str
    ) -> List[Dict[str, str]]:
        """Generate 5 interview questions and model answers."""
        if not self.is_live:
            return self._offline_interview_questions(job_position, job_desc, job_experience)

        prompt = (
            f"Generate 5 interview questions and answers for:\n"
            f"Job Position: {job_position}\n"
            f"Job Description: {job_desc}\n"
            f"Years of Experience: {job_experience}\n\n"
            f"Please provide a valid JSON array with this exact format:\n"
            f"[\n"
            f"  {{\n"
            f'    "Question": "Your interview question here?",\n'
            f'    "Answer": "Your detailed answer here."\n'
            f"  }}\n"
            f"]\n\n"
            f"Keep questions professional and relevant to the job requirements."
        )
        raw = self._call_gemini(prompt)
        parsed = _parse_json_payload(raw)
        if not isinstance(parsed, list) or not parsed:
            raise AIClientError("Invalid AI response format: expected a non-empty list.")
        for item in parsed:
            if not isinstance(item, dict) or not item.get("Question") or not item.get("Answer"):
                raise AIClientError("Invalid question item format from AI.")
        return [{"Question": str(item["Question"]), "Answer": str(item["Answer"])} for item in parsed]

    def evaluate_answer(
        self, question: str, user_ans: str, correct_ans: Optional[str] = None
    ) -> Dict[str, Any]:
        """Evaluate a candidate's answer and return a 1-10 rating plus feedback."""
        if not self.is_live:
            return self._offline_evaluate_answer(question, user_ans, correct_ans)

        prompt = (
            f"Question: {question}\n"
            f"User Answer: {user_ans}\n\n"
            f"Evaluate the user's answer for the given interview question.\n"
            f"Provide a rating out of 10 and feedback (3-5 lines) for improvement.\n"
            f"Respond in this exact JSON format:\n"
            f'{{\n  "rating": 7,\n  "feedback": "Your feedback here."\n}}'
        )
        raw = self._call_gemini(prompt)
        parsed = _parse_json_payload(raw)
        if not isinstance(parsed, dict) or "rating" not in parsed or "feedback" not in parsed:
            raise AIClientError("Invalid evaluation format from AI.")
        return {
            "rating": parsed["rating"],
            "feedback": str(parsed["feedback"]).strip(),
        }

    def generate_question_bank(
        self,
        job_position: str,
        job_desc: str,
        job_experience: str,
        type_question: str,
        company: str,
    ) -> List[Dict[str, str]]:
        """Generate 5 company/domain-specific interview prep questions and answers."""
        if not self.is_live:
            return self._offline_question_bank(
                job_position, job_desc, job_experience, type_question, company
            )

        prompt = (
            f"Given the following details:\n"
            f"- Job Position: {job_position}\n"
            f"- Job Description: {job_desc}\n"
            f"- Years of Experience: {job_experience}\n"
            f"- Type of Question: {type_question}\n"
            f"- Previous Questions from this Company: {company}\n\n"
            f"Please generate 5 interview questions relevant to the job position, experience level, "
            f"and question type provided. Each question should be accompanied by a comprehensive answer. "
            f'The output should be in JSON format with "Question" and "Answer" as fields.\n\n'
            f"Example format:\n"
            f'[\n  {{\n    "Question": "Your question here",\n    "Answer": "The corresponding answer here"\n  }}\n]'
        )
        raw = self._call_gemini(prompt)
        parsed = _parse_json_payload(raw)
        if not isinstance(parsed, list) or not parsed:
            raise AIClientError("Invalid AI response format for question bank.")
        for item in parsed:
            if not isinstance(item, dict) or not item.get("Question") or not item.get("Answer"):
                raise AIClientError("Invalid question item format from AI.")
        return [{"Question": str(item["Question"]), "Answer": str(item["Answer"])} for item in parsed]

    # --- Offline Deterministic Fallback Generators ---

    @staticmethod
    def _extract_skills(job_desc: str) -> List[str]:
        parts = [p.strip() for p in re.split(r"[,;/|]+", job_desc) if p.strip()]
        return parts[:4] if parts else ["system architecture", "testing", "APIs"]

    def _offline_interview_questions(
        self, job_position: str, job_desc: str, job_experience: str
    ) -> List[Dict[str, str]]:
        skills = self._extract_skills(job_desc)
        primary = skills[0]
        secondary = skills[1] if len(skills) > 1 else skills[0]
        exp_int = int(job_experience) if job_experience.isdigit() else 0
        level = "senior/architectural" if exp_int >= 5 else "practical mid-level" if exp_int >= 2 else "foundational"

        return [
            {
                "Question": f"For a {job_position} role ({job_experience} yrs exp), how would you design a scalable production service using {primary}?",
                "Answer": (
                    f"At a {level} bar, outline clear module boundaries, stateless request handling, "
                    f"caching, observability (structured logs and metrics), and graceful degradation under load when using {primary}."
                ),
            },
            {
                "Question": f"Describe a challenging bug or performance bottleneck you solved involving {secondary}. How did you diagnose and verify the fix?",
                "Answer": (
                    f"Use the STAR method: reproduce the issue with minimal inputs, profile CPU/memory/I/O or query plans, "
                    f"isolate the root cause in {secondary}, ship an automated regression test, and verify latency/error metrics in production."
                ),
            },
            {
                "Question": f"What trade-offs do you evaluate when choosing data persistence, API contracts, and error handling strategies in {job_desc}?",
                "Answer": (
                    "Compare consistency vs. availability, schema evolution/versioning, idempotency for retries, "
                    "input validation at boundaries, and explicit timeout/circuit-breaker policies."
                ),
            },
            {
                "Question": f"How do you ensure code quality, automated testing, and security best practices on a {job_position} team?",
                "Answer": (
                    "Combine unit, integration, and contract tests in CI, enforce linting/type checks, "
                    "sanitize inputs, manage secrets outside source control, and conduct focused code reviews."
                ),
            },
            {
                "Question": f"Tell me about a time you disagreed on a technical decision or had to deliver under tight deadlines as a {job_position}.",
                "Answer": (
                    "Frame the context objectively, show how you compared options with data or prototypes, "
                    "aligned stakeholders on scoped milestones, and documented follow-up tech debt transparently."
                ),
            },
        ]

    @staticmethod
    def _offline_evaluate_answer(
        question: str, user_ans: str, correct_ans: Optional[str] = None
    ) -> Dict[str, Any]:
        words = [w.lower() for w in re.findall(r"[a-zA-Z0-9_]+", user_ans)]
        word_count = len(words)

        overlap_bonus = 0
        if correct_ans:
            ref_words = {
                w.lower()
                for w in re.findall(r"[a-zA-Z0-9_]+", correct_ans)
                if len(w) > 4
            }
            matched = ref_words.intersection(words)
            overlap_bonus = min(3, len(matched))

        if word_count < 8:
            rating = 3
            feedback = (
                "Your answer is too brief to demonstrate depth. "
                "Try structuring your response with concrete context, technical trade-offs, and a measurable outcome. "
                "Adding specific examples from past work will significantly strengthen this answer."
            )
        elif word_count < 25:
            rating = min(8, 5 + overlap_bonus)
            feedback = (
                "You covered the main idea clearly, though more technical detail would elevate the response. "
                "Explain why you chose that approach over alternatives and mention edge cases or testing strategies. "
                "Connecting your points to production impact makes your answer stand out."
            )
        else:
            rating = min(9, 6 + overlap_bonus)
            feedback = (
                "Strong, well-structured answer with good depth and relevant technical reasoning. "
                "To reach a 10/10, quantify the impact (e.g., latency reduction, throughput, or reliability metrics) "
                "and briefly call out potential failure modes or trade-offs."
            )

        return {"rating": rating, "feedback": feedback}

    def _offline_question_bank(
        self,
        job_position: str,
        job_desc: str,
        job_experience: str,
        type_question: str,
        company: str,
    ) -> List[Dict[str, str]]:
        skills = self._extract_skills(job_desc)
        primary = skills[0]
        return [
            {
                "Question": f"[{company} - {type_question}] Explain core architecture and internals relevant to {primary} for a {job_position}.",
                "Answer": f"Break down execution flow, memory/concurrency model, and common pitfalls in {primary} at {job_experience} years of experience.",
            },
            {
                "Question": f"[{company} - {type_question}] How would you optimize a slow endpoint or workflow using {job_desc}?",
                "Answer": "Measure P95/P99 latency first, eliminate N+1 queries, introduce caching or async batching, and benchmark before/after.",
            },
            {
                "Question": f"[{company} - {type_question}] Design a fault-tolerant rate limiter or job queue suitable for {company}'s scale.",
                "Answer": "Discuss token bucket / sliding window algorithms, Redis atomic counters, idempotent workers, and dead-letter queues.",
            },
            {
                "Question": f"[{company} - {type_question}] How do you handle schema migrations and zero-downtime deployments?",
                "Answer": "Use expand-and-contract migrations, backward-compatible APIs, feature flags, canary rollouts, and automated rollback triggers.",
            },
            {
                "Question": f"[{company} - {type_question}] Describe a complex debugging scenario in {primary} and the lessons you applied afterward.",
                "Answer": "Highlight hypothesis-driven debugging, observability instrumentation, root-cause postmortems, and preventative guardrails.",
            },
        ]
