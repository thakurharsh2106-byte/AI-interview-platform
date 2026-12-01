"""SQLite persistence layer mirroring the original Drizzle PostgreSQL schema."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .seed_data import COURSES_SEED


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt:digest hash."""
    try:
        salt_hex, digest_hex = stored_hash.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(candidate, expected)


class Database:
    """Manages SQLite connections, schema initialization, and CRUD operations."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_courses_if_empty()
        self._seed_demo_user_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS mock_interview (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    json_mock_resp TEXT NOT NULL,
                    job_position TEXT NOT NULL,
                    job_desc TEXT NOT NULL,
                    job_experience TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT,
                    mock_id TEXT NOT NULL UNIQUE
                );

                CREATE TABLE IF NOT EXISTS question (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mock_question_json_resp TEXT NOT NULL,
                    job_position TEXT NOT NULL,
                    job_desc TEXT NOT NULL,
                    job_experience TEXT NOT NULL,
                    type_question TEXT NOT NULL,
                    company TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT,
                    mock_id TEXT NOT NULL UNIQUE
                );

                CREATE TABLE IF NOT EXISTS user_answer (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mock_id_ref TEXT NOT NULL,
                    question TEXT NOT NULL,
                    correct_ans TEXT,
                    user_ans TEXT,
                    feedback TEXT,
                    rating TEXT,
                    user_email TEXT,
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS units (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                    sort_order INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE CASCADE,
                    sort_order INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS challenges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
                    type TEXT NOT NULL,
                    duo_question TEXT NOT NULL,
                    sort_order INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS challenge_options (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    challenge_id INTEGER NOT NULL REFERENCES challenges(id) ON DELETE CASCADE,
                    text TEXT NOT NULL,
                    correct INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_progress (
                    user_id TEXT PRIMARY KEY,
                    user_name TEXT NOT NULL DEFAULT 'Candidate',
                    active_course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
                    hearts INTEGER NOT NULL DEFAULT 5,
                    points INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS challenge_progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    challenge_id INTEGER NOT NULL REFERENCES challenges(id) ON DELETE CASCADE,
                    completed INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(user_id, challenge_id)
                );

                CREATE TABLE IF NOT EXISTS newsletter (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    new_name TEXT,
                    new_email TEXT,
                    new_message TEXT,
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_courses_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
            if count > 0:
                return
            for course in COURSES_SEED:
                cur = conn.execute(
                    "INSERT INTO courses (title) VALUES (?)", (course["title"],)
                )
                course_id = cur.lastrowid
                for unit in course["units"]:
                    u_cur = conn.execute(
                        "INSERT INTO units (title, description, course_id, sort_order) VALUES (?, ?, ?, ?)",
                        (unit["title"], unit["description"], course_id, unit["order"]),
                    )
                    unit_id = u_cur.lastrowid
                    for lesson in unit["lessons"]:
                        l_cur = conn.execute(
                            "INSERT INTO lessons (title, unit_id, sort_order) VALUES (?, ?, ?)",
                            (lesson["title"], unit_id, lesson["order"]),
                        )
                        lesson_id = l_cur.lastrowid
                        for ch in lesson["challenges"]:
                            c_cur = conn.execute(
                                "INSERT INTO challenges (lesson_id, type, duo_question, sort_order) VALUES (?, ?, ?, ?)",
                                (lesson_id, ch["type"], ch["question"], ch["order"]),
                            )
                            challenge_id = c_cur.lastrowid
                            for opt in ch["options"]:
                                conn.execute(
                                    "INSERT INTO challenge_options (challenge_id, text, correct) VALUES (?, ?, ?)",
                                    (challenge_id, opt["text"], 1 if opt["correct"] else 0),
                                )

    # --- Mock Interviews ---

    def insert_interview(
        self,
        mock_id: str,
        json_mock_resp: str,
        job_position: str,
        job_desc: str,
        job_experience: str,
        created_by: str,
        created_at: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO mock_interview
                (mock_id, json_mock_resp, job_position, job_desc, job_experience, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (mock_id, json_mock_resp, job_position, job_desc, job_experience, created_by, created_at),
            )

    def list_interviews(self, created_by: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mock_interview WHERE created_by = ? ORDER BY id DESC",
                (created_by,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_interview(self, mock_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM mock_interview WHERE mock_id = ?",
                (mock_id,),
            ).fetchone()
            return dict(row) if row else None

    # --- User Answers & Feedback ---

    def insert_user_answer(
        self,
        mock_id_ref: str,
        question: str,
        correct_ans: str,
        user_ans: str,
        feedback: str,
        rating: str,
        user_email: str,
        created_at: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_answer
                (mock_id_ref, question, correct_ans, user_ans, feedback, rating, user_email, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mock_id_ref, question, correct_ans, user_ans, feedback, rating, user_email, created_at),
            )

    def get_feedback_for_interview(self, mock_id_ref: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM user_answer WHERE mock_id_ref = ? ORDER BY id ASC",
                (mock_id_ref,),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- Question Bank (PYQ) ---

    def insert_question_set(
        self,
        mock_id: str,
        mock_question_json_resp: str,
        job_position: str,
        job_desc: str,
        job_experience: str,
        type_question: str,
        company: str,
        created_by: str,
        created_at: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO question
                (mock_id, mock_question_json_resp, job_position, job_desc, job_experience, type_question, company, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mock_id,
                    mock_question_json_resp,
                    job_position,
                    job_desc,
                    job_experience,
                    type_question,
                    company,
                    created_by,
                    created_at,
                ),
            )

    def list_question_sets(self, created_by: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM question WHERE created_by = ? ORDER BY id DESC",
                (created_by,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_question_set(self, mock_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM question WHERE mock_id = ?",
                (mock_id,),
            ).fetchone()
            return dict(row) if row else None

    # --- Tech Quiz (DuoGame) ---

    def get_or_create_user_progress(self, user_id: str, user_name: str = "Candidate") -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM user_progress WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row:
                return dict(row)
            first_course = conn.execute("SELECT id FROM courses ORDER BY id ASC LIMIT 1").fetchone()
            active_course_id = first_course[0] if first_course else None
            conn.execute(
                "INSERT INTO user_progress (user_id, user_name, active_course_id, hearts, points) VALUES (?, ?, ?, 5, 0)",
                (user_id, user_name, active_course_id),
            )
            row = conn.execute(
                "SELECT * FROM user_progress WHERE user_id = ?", (user_id,)
            ).fetchone()
            return dict(row)

    def update_user_progress(
        self,
        user_id: str,
        *,
        active_course_id: Optional[int] = None,
        hearts: Optional[int] = None,
        points: Optional[int] = None,
    ) -> Dict[str, Any]:
        self.get_or_create_user_progress(user_id)
        with self._connect() as conn:
            if active_course_id is not None:
                conn.execute(
                    "UPDATE user_progress SET active_course_id = ? WHERE user_id = ?",
                    (active_course_id, user_id),
                )
            if hearts is not None:
                conn.execute(
                    "UPDATE user_progress SET hearts = ? WHERE user_id = ?",
                    (max(0, min(5, hearts)), user_id),
                )
            if points is not None:
                conn.execute(
                    "UPDATE user_progress SET points = ? WHERE user_id = ?",
                    (max(0, points), user_id),
                )
            row = conn.execute(
                "SELECT * FROM user_progress WHERE user_id = ?", (user_id,)
            ).fetchone()
            return dict(row)

    def list_courses(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM courses ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def get_course_challenges(self, course_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.id AS challenge_id,
                    c.duo_question,
                    l.title AS lesson_title,
                    u.title AS unit_title
                FROM challenges c
                JOIN lessons l ON c.lesson_id = l.id
                JOIN units u ON l.unit_id = u.id
                WHERE u.course_id = ?
                ORDER BY u.sort_order ASC, l.sort_order ASC, c.sort_order ASC
                """,
                (course_id,),
            ).fetchall()
            challenges = []
            for row in rows:
                opts = conn.execute(
                    "SELECT id, text, correct FROM challenge_options WHERE challenge_id = ? ORDER BY id ASC",
                    (row["challenge_id"],),
                ).fetchall()
                challenges.append(
                    {
                        "id": row["challenge_id"],
                        "question": row["duo_question"],
                        "lesson_title": row["lesson_title"],
                        "unit_title": row["unit_title"],
                        "options": [
                            {"id": o["id"], "text": o["text"], "correct": bool(o["correct"])}
                            for o in opts
                        ],
                    }
                )
            return challenges

    def mark_challenge_completed(self, user_id: str, challenge_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO challenge_progress (user_id, challenge_id, completed)
                VALUES (?, ?, 1)
                ON CONFLICT(user_id, challenge_id) DO UPDATE SET completed = 1
                """,
                (user_id, challenge_id),
            )

    def save_newsletter_message(self, name: str, email: str, message: str, created_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO newsletter (new_name, new_email, new_message, created_at) VALUES (?, ?, ?, ?)",
                (name, email, message, created_at),
            )

    # --- Users & Sessions ---

    def _seed_demo_user_if_empty(self) -> None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?", ("demo@ai-interview.local",)
            ).fetchone()
            if existing:
                return
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                ("Demo Candidate", "demo@ai-interview.local", hash_password("demo1234"), now),
            )

    def create_user(self, name: str, email: str, password: str) -> Dict[str, Any]:
        normalized_email = email.strip().lower()
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (name.strip(), normalized_email, hash_password(password), now),
            )
            row = conn.execute(
                "SELECT id, name, email, created_at FROM users WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
            return dict(row) if row else None

    def update_user_profile(self, user_id: int, name: str, email: str) -> Dict[str, Any]:
        normalized_email = email.strip().lower()
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET name = ?, email = ? WHERE id = ?",
                (name.strip(), normalized_email, user_id),
            )
            row = conn.execute(
                "SELECT id, name, email, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row)

    def create_session(self, user_id: int, ttl_days: int = 7) -> str:
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires = now + timedelta(days=ttl_days)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (token, user_id, expires.isoformat(), now.isoformat()),
            )
        return token

    def get_user_by_session(self, token: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.name, u.email, u.created_at, s.expires_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            if not row:
                return None
            expires_at = datetime.fromisoformat(row["expires_at"])
            if expires_at < datetime.now(timezone.utc):
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                return None
            return {
                "id": row["id"],
                "name": row["name"],
                "email": row["email"],
                "created_at": row["created_at"],
            }

    def delete_session(self, token: str) -> None:
        if not token:
            return
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
