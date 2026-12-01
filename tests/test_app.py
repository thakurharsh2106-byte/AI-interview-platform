"""Unit and integration tests for AI Mock Interview Python web & CLI project."""

from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from ai_mock_interview.ai_client import GeminiInterviewClient, _parse_json_payload
from ai_mock_interview.cli import TerminalApp
from ai_mock_interview.config import Settings
from ai_mock_interview.db import Database
from ai_mock_interview.services import InterviewService, ValidationError
from ai_mock_interview.web import create_app


class TestAIMockInterview(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"
        self.settings = Settings(
            gemini_api_key="",
            gemini_model="gemini-2.5-flash",
            user_email="tester@local.dev",
            user_name="Tester",
            db_path=self.db_path,
        )
        self.db = Database(self.db_path)
        self.ai = GeminiInterviewClient(api_key="")
        self.service = InterviewService(
            db=self.db,
            ai=self.ai,
            user_email="tester@local.dev",
            user_name="Tester",
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_json_fence_stripping(self) -> None:
        raw = '```json\n[{"Question": "Q1?", "Answer": "A1"}]\n```'
        parsed = _parse_json_payload(raw)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["Question"], "Q1?")

    def test_create_interview_and_feedback_flow(self) -> None:
        mock_id, questions = self.service.create_interview(
            "Backend Developer", "Python, FastAPI, SQL", "4"
        )
        self.assertEqual(len(questions), 5)

        ev = self.service.submit_answer(
            mock_id,
            questions[0]["Question"],
            questions[0]["Answer"],
            "I design modular stateless APIs with connection pooling, caching, metrics, and thorough automated tests.",
        )
        self.assertGreaterEqual(int(ev["rating"]), 1)
        self.assertLessEqual(int(ev["rating"]), 10)

        report = self.service.get_feedback_report(mock_id)
        self.assertEqual(len(report["answers"]), 1)
        self.assertGreater(report["overall_rating"], 0)

    def test_validation_guards(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.create_interview("Dev", "Python", "99")
        with self.assertRaises(ValidationError):
            self.service.submit_answer("id-1", "Q?", "A", "short")

    def test_question_bank_and_quiz(self) -> None:
        qb_id, items = self.service.create_question_bank(
            "Full Stack Developer", "React, Node, PostgreSQL", "2", "System Design", "Stripe"
        )
        self.assertEqual(len(items), 5)
        loaded = self.service.get_question_bank(qb_id)
        self.assertIsNotNone(loaded)

        courses = self.service.list_courses()
        self.assertGreaterEqual(len(courses), 2)
        challenges = self.service.get_course_challenges(courses[0]["id"])
        self.assertGreater(len(challenges), 0)

        p1 = self.service.record_quiz_answer(challenges[0]["id"], True)
        self.assertEqual(p1["points"], 10)
        p2 = self.service.record_quiz_answer(challenges[0]["id"], False)
        self.assertEqual(p2["hearts"], 4)

    def test_demo_cli_runs_cleanly(self) -> None:
        app = TerminalApp(settings=self.settings)
        exit_code = app.run_demo()
        self.assertEqual(exit_code, 0)

    def test_web_auth_and_end_to_end_flows(self) -> None:
        web_app = create_app(settings=self.settings)
        client = TestClient(web_app)

        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Log In", home.text)

        # Unauthenticated requests to protected endpoints must return 401
        self.assertEqual(client.get("/api/interviews").status_code, 401)
        self.assertEqual(client.get("/api/quiz").status_code, 401)

        # Sign up new user
        signup_res = client.post(
            "/api/auth/signup",
            json={"name": "Harsh", "email": "harsh@example.com", "password": "secret123"},
        )
        self.assertEqual(signup_res.status_code, 201)
        self.assertTrue(signup_res.json()["authenticated"])

        # Duplicate signup blocked
        dup_res = client.post(
            "/api/auth/signup",
            json={"name": "Harsh 2", "email": "harsh@example.com", "password": "secret123"},
        )
        self.assertEqual(dup_res.status_code, 409)

        health = client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["authenticated"])

        created = client.post(
            "/api/interviews",
            json={
                "jobPosition": "Full Stack Engineer",
                "jobDesc": "Python, FastAPI, React, SQLite",
                "jobExperience": "3",
            },
        )
        self.assertEqual(created.status_code, 201)
        mock_id = created.json()["mockId"]
        first_q = created.json()["questions"][0]

        ans_res = client.post(
            f"/api/interviews/{mock_id}/answer",
            json={
                "question": first_q["Question"],
                "correctAns": first_q["Answer"],
                "userAns": "I build clean REST APIs with FastAPI, Pydantic validation, connection pooling, and automated tests.",
            },
        )
        self.assertEqual(ans_res.status_code, 200)
        self.assertGreaterEqual(int(ans_res.json()["rating"]), 1)

        fb = client.get(f"/api/interviews/{mock_id}/feedback")
        self.assertEqual(fb.status_code, 200)
        self.assertGreater(fb.json()["overallRating"], 0)

        qb = client.post(
            "/api/questions",
            json={
                "jobPosition": "Backend Engineer",
                "jobDesc": "Python, Redis",
                "jobExperience": "2",
                "typeQuestion": "System Design",
                "company": "Google",
            },
        )
        self.assertEqual(qb.status_code, 201)

        quiz = client.get("/api/quiz")
        self.assertEqual(quiz.status_code, 200)
        self.assertGreater(len(quiz.json()["challenges"]), 0)

        # Logout and switch to demo account -> verifies per-user isolation
        self.assertEqual(client.post("/api/auth/logout").status_code, 200)
        self.assertEqual(client.get("/api/interviews").status_code, 401)

        # Wrong password rejected
        bad_login = client.post(
            "/api/auth/login",
            json={"email": "harsh@example.com", "password": "wrongpassword"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Demo login works and cannot see Harsh's private interview
        demo_res = client.post("/api/auth/demo")
        self.assertEqual(demo_res.status_code, 200)
        self.assertEqual(client.get(f"/api/interviews/{mock_id}").status_code, 404)

        nl = client.post(
            "/api/newsletter",
            json={"name": "Alex", "email": "alex@example.com", "message": "Great platform!"},
        )
        self.assertEqual(nl.status_code, 200)
        self.assertTrue(nl.json()["success"])


if __name__ == "__main__":
    unittest.main()
