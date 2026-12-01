"""Interactive terminal UI and command handlers for AI Mock Interview."""

import shutil
import subprocess
import sys
from typing import Dict, List, Optional

from .ai_client import AIClientError, GeminiInterviewClient
from .config import Settings, get_settings, save_env_value
from .db import Database
from .services import InterviewService, ValidationError


class Style:
    """ANSI terminal colors (automatically disabled when stdout is not a TTY)."""

    ENABLED = sys.stdout.isatty()
    RESET = "\033[0m" if ENABLED else ""
    BOLD = "\033[1m" if ENABLED else ""
    DIM = "\033[2m" if ENABLED else ""
    CYAN = "\033[36m" if ENABLED else ""
    GREEN = "\033[32m" if ENABLED else ""
    YELLOW = "\033[33m" if ENABLED else ""
    RED = "\033[31m" if ENABLED else ""
    BLUE = "\033[34m" if ENABLED else ""
    MAGENTA = "\033[35m" if ENABLED else ""


def banner(title: str) -> None:
    width = 68
    print()
    print(f"{Style.CYAN}{'=' * width}{Style.RESET}")
    print(f"{Style.BOLD}{Style.CYAN}  {title}{Style.RESET}")
    print(f"{Style.CYAN}{'=' * width}{Style.RESET}")


def section(title: str) -> None:
    print(f"\n{Style.BOLD}{Style.BLUE}--- {title} ---{Style.RESET}")


def success(msg: str) -> None:
    print(f"{Style.GREEN}[OK] {msg}{Style.RESET}")


def warn(msg: str) -> None:
    print(f"{Style.YELLOW}[!] {msg}{Style.RESET}")


def error(msg: str) -> None:
    print(f"{Style.RED}[ERROR] {msg}{Style.RESET}")


def speak_text(text: str, enabled: bool) -> None:
    """Optional macOS text-to-speech using built-in `say` command."""
    if not enabled:
        return
    if shutil.which("say"):
        try:
            subprocess.Popen(["say", text])
        except OSError:
            pass


def prompt_non_empty(label: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        val = input(f"{Style.BOLD}{label}{suffix}: {Style.RESET}").strip()
        if not val and default is not None:
            return default
        if val:
            return val
        warn("This field cannot be empty.")


def prompt_multiline_answer() -> str:
    print(
        f"{Style.DIM}Enter your answer (type 'END' on a new line to submit, "
        f"'SKIP' to skip, or single-line answer followed by Enter + END):{Style.RESET}"
    )
    lines: List[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip().upper() == "END":
            break
        if not lines and line.strip().upper() == "SKIP":
            return ""
        lines.append(line)
    return "\n".join(lines).strip()


def print_feedback_report(report: Dict) -> None:
    interview = report["interview"]
    answers = report["answers"]
    overall = report["overall_rating"]

    banner("Interview Feedback Report")
    if interview:
        print(
            f"Role: {Style.BOLD}{interview['job_position']}{Style.RESET} | "
            f"Experience: {interview['job_experience']} yrs | "
            f"Date: {interview['created_at']}"
        )
        print(f"Interview ID: {Style.DIM}{interview['mock_id']}{Style.RESET}")

    if not answers:
        warn("No evaluated answers found for this interview yet.")
        return

    grade_color = Style.GREEN if overall >= 5 else Style.RED
    print(f"\nOverall Interview Grade: {grade_color}{Style.BOLD}{overall}/10{Style.RESET}")
    print(f"{Style.DIM}Detailed breakdown per question:{Style.RESET}\n")

    for idx, item in enumerate(answers, start=1):
        print(f"{Style.BOLD}Q{idx}. {item['question']}{Style.RESET}")
        print(f"  {Style.YELLOW}Rating:{Style.RESET} {item['rating']}/10")
        print(f"  {Style.CYAN}Your Answer:{Style.RESET} {item['user_ans']}")
        print(f"  {Style.GREEN}Model Answer:{Style.RESET} {item['correct_ans']}")
        print(f"  {Style.MAGENTA}Feedback:{Style.RESET} {item['feedback']}\n")


class TerminalApp:
    """Interactive terminal interface for AI Mock Interview."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.tts_enabled = False
        self._init_service()

    def _init_service(self) -> None:
        self.db = Database(self.settings.db_path)
        self.ai = GeminiInterviewClient(
            api_key=self.settings.gemini_api_key,
            model=self.settings.gemini_model,
        )
        self.service = InterviewService(
            db=self.db,
            ai=self.ai,
            user_email=self.settings.user_email,
            user_name=self.settings.user_name,
        )

    def _mode_label(self) -> str:
        if self.ai.is_live:
            return f"{Style.GREEN}Gemini Live ({self.settings.gemini_model}){Style.RESET}"
        return f"{Style.YELLOW}Offline Demo Mode (set GEMINI_API_KEY for live Gemini){Style.RESET}"

    def run_interactive(self) -> int:
        try:
            while True:
                interviews = self.service.list_interviews()
                qbanks = self.service.list_question_banks()
                progress = self.service.get_quiz_progress()

                banner("AI-Powered Mock Interview Platform (Python Terminal)")
                print(
                    f"User: {Style.BOLD}{self.settings.user_name}{Style.RESET} "
                    f"({self.settings.user_email})"
                )
                print(f"AI Engine: {self._mode_label()}")
                print(
                    f"Stats: {len(interviews)} interviews | {len(qbanks)} question banks | "
                    f"Quiz: {progress['points']} XP, {progress['hearts']} hearts"
                )
                print()
                print("  1. Start New Mock Interview")
                print("  2. Recent Interviews (Start / Retake / View Feedback)")
                print("  3. Question Bank (Company & Domain Prep / PYQ)")
                print("  4. Tech Practice Quiz (DuoGame)")
                print("  5. How It Works")
                print("  6. Settings (Configure Gemini API Key / Profile / TTS)")
                print("  0. Exit")
                print()

                choice = input(f"{Style.BOLD}Select an option [0-6]: {Style.RESET}").strip()
                if choice == "1":
                    self._flow_new_interview()
                elif choice == "2":
                    self._flow_recent_interviews()
                elif choice == "3":
                    self._flow_question_bank()
                elif choice == "4":
                    self._flow_tech_quiz()
                elif choice == "5":
                    self._flow_how_it_works()
                elif choice == "6":
                    self._flow_settings()
                elif choice == "0":
                    print("Goodbye! Keep practicing.")
                    return 0
                else:
                    warn("Invalid choice. Please enter a number between 0 and 6.")
        except (EOFError, KeyboardInterrupt):
            print("\nSession ended. Goodbye!")
            return 0

    def _flow_new_interview(self) -> None:
        section("Create New Mock Interview")
        position = prompt_non_empty("Job Role / Job Position (e.g. Full Stack Developer)")
        desc = prompt_non_empty("Job Description / Tech Stack (e.g. Python, FastAPI, React, SQL)")
        exp = prompt_non_empty("Years of Experience (0-50)", default="2")

        print(f"\n{Style.DIM}Generating 5 tailored interview questions...{Style.RESET}")
        try:
            mock_id, questions = self.service.create_interview(position, desc, exp)
        except (ValidationError, AIClientError) as exc:
            error(str(exc))
            return

        success(f"Interview created (ID: {mock_id}) with {len(questions)} questions.")
        start_now = input("Start answering questions now? [Y/n]: ").strip().lower()
        if start_now in ("", "y", "yes"):
            self._conduct_interview(mock_id, questions)

    def _conduct_interview(self, mock_id: str, questions: List[Dict[str, str]]) -> None:
        banner("Mock Interview Session")
        print(
            f"{Style.DIM}Note: Answer each question thoroughly (>10 characters) "
            f"to receive an AI rating and detailed feedback.{Style.RESET}"
        )

        for idx, item in enumerate(questions, start=1):
            section(f"Question {idx} of {len(questions)}")
            print(f"{Style.BOLD}{item['Question']}{Style.RESET}\n")
            speak_text(item["Question"], self.tts_enabled)

            ans = prompt_multiline_answer()
            if not ans:
                warn(f"Skipped Question {idx}.")
                continue

            print(f"{Style.DIM}Evaluating your answer...{Style.RESET}")
            try:
                result = self.service.submit_answer(
                    mock_id=mock_id,
                    question=item["Question"],
                    correct_ans=item["Answer"],
                    user_ans=ans,
                )
                success(f"Saved! Rating: {result['rating']}/10")
                print(f"{Style.MAGENTA}Feedback:{Style.RESET} {result['feedback']}")
            except (ValidationError, AIClientError) as exc:
                error(str(exc))

        report = self.service.get_feedback_report(mock_id)
        print_feedback_report(report)
        input(f"{Style.DIM}Press Enter to return to dashboard...{Style.RESET}")

    def _flow_recent_interviews(self) -> None:
        section("Recent Mock Interviews")
        interviews = self.service.list_interviews()
        if not interviews:
            warn("No interviews found yet. Create one from option 1!")
            return

        for idx, item in enumerate(interviews, start=1):
            print(
                f"  {idx}. {Style.BOLD}{item['job_position']}{Style.RESET} "
                f"({item['job_experience']} yrs) - {item['created_at']} "
                f"[{Style.DIM}{item['mock_id'][:8]}{Style.RESET}]"
            )

        raw = input("\nSelect interview # (or Enter to go back): ").strip()
        if not raw:
            return
        if not raw.isdigit() or not (1 <= int(raw) <= len(interviews)):
            warn("Invalid selection.")
            return

        selected = interviews[int(raw) - 1]
        action = input("Choose action: [S]tart/Retake or [F]eedback? [F/s]: ").strip().lower()
        if action == "s":
            loaded = self.service.get_interview_with_questions(selected["mock_id"])
            if loaded:
                _, questions = loaded
                self._conduct_interview(selected["mock_id"], questions)
        else:
            report = self.service.get_feedback_report(selected["mock_id"])
            print_feedback_report(report)
            input(f"{Style.DIM}Press Enter to continue...{Style.RESET}")

    def _flow_question_bank(self) -> None:
        section("Question Bank (Company & Domain Prep)")
        print("  1. Generate New Question Set")
        print("  2. Browse Saved Question Sets")
        print("  0. Back")
        choice = input("Select [0-2]: ").strip()

        if choice == "1":
            position = prompt_non_empty("Job Role / Position")
            desc = prompt_non_empty("Job Description / Tech Stack")
            q_type = prompt_non_empty("Type of Questions (e.g. System Design, Python, DSA)")
            company = prompt_non_empty("Target Company (e.g. Google, Microsoft, Stripe)")
            exp = prompt_non_empty("Years of Experience (0-50)", default="2")

            print(f"\n{Style.DIM}Generating 5 prep questions...{Style.RESET}")
            try:
                mock_id, questions = self.service.create_question_bank(
                    position, desc, exp, q_type, company
                )
            except (ValidationError, AIClientError) as exc:
                error(str(exc))
                return
            success(f"Question set saved (ID: {mock_id}).")
            self._display_question_set(questions)
        elif choice == "2":
            sets = self.service.list_question_banks()
            if not sets:
                warn("No saved question sets yet.")
                return
            for idx, item in enumerate(sets, start=1):
                print(
                    f"  {idx}. {Style.BOLD}{item['job_position']}{Style.RESET} @ {item['company']} "
                    f"[{item['type_question']}] ({item['created_at']})"
                )
            raw = input("\nSelect # to view (or Enter to go back): ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(sets):
                loaded = self.service.get_question_bank(sets[int(raw) - 1]["mock_id"])
                if loaded:
                    _, questions = loaded
                    self._display_question_set(questions)

    def _display_question_set(self, questions: List[Dict[str, str]]) -> None:
        banner("Prep Questions & Model Answers")
        for idx, item in enumerate(questions, start=1):
            print(f"{Style.BOLD}Q{idx}. {item['Question']}{Style.RESET}")
            show = input(f"{Style.DIM}Press Enter to reveal answer (or 's' to skip): {Style.RESET}").strip().lower()
            if show != "s":
                print(f"{Style.GREEN}Answer:{Style.RESET} {item['Answer']}\n")
            else:
                print()

    def _flow_tech_quiz(self) -> None:
        section("Tech Practice Quiz (DuoGame)")
        courses = self.service.list_courses()
        progress = self.service.get_quiz_progress()
        print(f"Current Progress: {progress['points']} XP | {progress['hearts']} hearts")

        if progress["hearts"] <= 0:
            refill = input("You have 0 hearts! Refill hearts for free? [Y/n]: ").strip().lower()
            if refill in ("", "y", "yes"):
                progress = self.service.refill_hearts()
                success("Hearts refilled to 5!")
            else:
                return

        print("\nAvailable Courses:")
        for c in courses:
            marker = " (active)" if c["id"] == progress["active_course_id"] else ""
            print(f"  {c['id']}. {c['title']}{marker}")

        raw_id = input("Select course ID (or Enter for active): ").strip()
        course_id = int(raw_id) if raw_id.isdigit() else progress["active_course_id"]
        if not course_id:
            warn("No course selected.")
            return

        self.service.select_course(course_id)
        challenges = self.service.get_course_challenges(course_id)
        if not challenges:
            warn("No challenges found for this course.")
            return

        for idx, ch in enumerate(challenges, start=1):
            progress = self.service.get_quiz_progress()
            if progress["hearts"] <= 0:
                error("Out of hearts! Refill hearts from the Tech Quiz menu to continue.")
                break

            print(
                f"\n{Style.DIM}[{ch['unit_title']} > {ch['lesson_title']}]{Style.RESET} "
                f"(Hearts: {progress['hearts']} | XP: {progress['points']})"
            )
            print(f"{Style.BOLD}Q{idx}. {ch['question']}{Style.RESET}")
            for o_idx, opt in enumerate(ch["options"], start=1):
                print(f"  {o_idx}. {opt['text']}")

            ans = input("Your choice (number, or 'q' to quit quiz): ").strip()
            if ans.lower() == "q":
                break
            if not ans.isdigit() or not (1 <= int(ans) <= len(ch["options"])):
                warn("Invalid option, skipping.")
                continue

            chosen = ch["options"][int(ans) - 1]
            updated = self.service.record_quiz_answer(ch["id"], chosen["correct"])
            if chosen["correct"]:
                success(f"Correct! +10 XP (Total: {updated['points']} XP)")
            else:
                correct_text = next(o["text"] for o in ch["options"] if o["correct"])
                error(f"Incorrect. Correct answer: {correct_text} (Hearts left: {updated['hearts']})")

    @staticmethod
    def _flow_how_it_works() -> None:
        banner("How It Works")
        print("Step 1: Prepare for the Interview")
        print("  Select 'Start New Mock Interview' and enter your job role, tech stack, and experience.")
        print("\nStep 2: Complete the AI Interview")
        print("  Answer the 5 tailored interview questions directly in your terminal.")
        print("\nStep 3: Receive Feedback & Grade")
        print("  Get a rating out of 10 per question, actionable feedback, model answers, and an overall grade.\n")
        input(f"{Style.DIM}Press Enter to return...{Style.RESET}")

    def _flow_settings(self) -> None:
        section("Settings")
        print(f"  1. Set / Update GEMINI_API_KEY (current: {'configured' if self.settings.has_api_key else 'not set'})")
        print(f"  2. Update User Name / Email (current: {self.settings.user_name} <{self.settings.user_email}>)")
        print(f"  3. Toggle macOS Text-to-Speech ('say') (current: {'ON' if self.tts_enabled else 'OFF'})")
        print("  0. Back")
        choice = input("Select [0-3]: ").strip()

        if choice == "1":
            key = input("Enter GEMINI_API_KEY (leave blank to switch to Offline Demo Mode): ").strip()
            save_env_value("GEMINI_API_KEY", key)
            self.settings = get_settings()
            self._init_service()
            success("GEMINI_API_KEY updated in .env.")
        elif choice == "2":
            name = prompt_non_empty("User Name", default=self.settings.user_name)
            email = prompt_non_empty("User Email", default=self.settings.user_email)
            save_env_value("USER_NAME", name)
            save_env_value("USER_EMAIL", email)
            self.settings = get_settings()
            self._init_service()
            success("Profile updated in .env.")
        elif choice == "3":
            self.tts_enabled = not self.tts_enabled
            success(f"Text-to-Speech is now {'ON' if self.tts_enabled else 'OFF'}.")

    def run_demo(self) -> int:
        """Run a non-interactive end-to-end terminal walkthrough of the full platform."""
        banner("AI Mock Interview - Automated Terminal Walkthrough")
        print(f"AI Engine: {self._mode_label()}")
        print(f"Database: {self.settings.db_path}\n")

        section("Step 1: Creating Mock Interview (Python Backend Engineer, 3 yrs)")
        mock_id, questions = self.service.create_interview(
            job_position="Python Backend Engineer",
            job_desc="Python, FastAPI, PostgreSQL, Redis, Docker",
            job_experience="3",
        )
        success(f"Generated {len(questions)} questions (Interview ID: {mock_id})")

        sample_answers = [
            "I design stateless FastAPI services behind a load balancer, use connection pooling for PostgreSQL, cache hot reads in Redis, and expose Prometheus metrics.",
            "We isolated an N+1 query in SQLAlchemy using query profiling and eager loading, cutting P95 latency from 420ms to 45ms with regression tests.",
            "I use idempotency keys on mutating endpoints, Pydantic boundary validation, explicit timeouts, and structured error envelopes.",
            "Our CI pipeline runs pytest, mypy, and ruff on every PR, uses parameterized SQL queries, and loads secrets from environment managers.",
            "When migrating a live schema, I proposed expand-and-contract deployment with feature flags so we shipped safely without downtime.",
        ]

        section("Step 2: Answering & Evaluating All 5 Questions")
        for idx, (q, ans) in enumerate(zip(questions, sample_answers), start=1):
            print(f"\n{Style.BOLD}Q{idx}: {q['Question']}{Style.RESET}")
            print(f"Answer: {ans}")
            ev = self.service.submit_answer(mock_id, q["Question"], q["Answer"], ans)
            success(f"Evaluated -> Rating: {ev['rating']}/10")

        section("Step 3: Generating Overall Grade & Detailed Feedback")
        report = self.service.get_feedback_report(mock_id)
        print_feedback_report(report)

        section("Step 4: Generating Company Question Bank (Google - System Design)")
        qb_id, qb_questions = self.service.create_question_bank(
            job_position="Backend Engineer",
            job_desc="Distributed Systems, Python, Go, Kubernetes",
            job_experience="3",
            type_question="System Design",
            company="Google",
        )
        success(f"Created Question Bank ({qb_id}) with {len(qb_questions)} items:")
        for idx, item in enumerate(qb_questions[:2], start=1):
            print(f"  {idx}. {item['Question']}")

        section("Step 5: Tech Practice Quiz Check")
        courses = self.service.list_courses()
        challenges = self.service.get_course_challenges(courses[0]["id"])
        first_ch = challenges[0]
        correct_opt = next(o for o in first_ch["options"] if o["correct"])
        progress = self.service.record_quiz_answer(first_ch["id"], True)
        success(
            f"Answered '{first_ch['question']}' -> '{correct_opt['text']}' | "
            f"XP: {progress['points']}, Hearts: {progress['hearts']}"
        )
        return 0
