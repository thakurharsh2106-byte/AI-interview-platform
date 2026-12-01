# AI-Powered Mock Interview Platform (Python Web & Terminal Edition)

Python full-stack port of [modamaan/Ai-mock-Interview](https://github.com/modamaan/Ai-mock-Interview), featuring a FastAPI + HTML/CSS/JS web application with user authentication (Sign Up / Log In / Demo Account) and an interactive terminal CLI backed by SQLite and Gemini 2.5 Flash (with automatic Offline Demo Mode when no API key is configured).

## Features
- **Login & Sign-Up System**: Salted PBKDF2-HMAC-SHA256 password hashing, HttpOnly cookie sessions stored in SQLite, per-user data isolation, plus a one-click **Demo Account** (`demo@ai-interview.local` / `demo1234`).
- **Interactive Web Platform**: Dashboard, Mock Interview Session (optional webcam preview, browser speech-to-text, and text-to-speech playback), Detailed Feedback & Overall Grade Report, Question Bank (PYQ), Tech Practice Quiz (DuoGame), Upgrade Plans, How It Works, Contact/Newsletter, Light/Dark theme, and Settings modal.
- **AI Mock Interviews**: Generate 5 tailored interview questions & model answers for any job role, tech stack, and experience level (`0–50` years).
- **Real-Time Answer Evaluation**: Submit answers and receive a `1–10` rating, actionable feedback, model answer comparison, and an overall interview grade.
- **Question Bank (Company & Domain Prep / PYQ)**: Generate and review 5-question prep sets tailored to a target company and question type.
- **Tech Practice Quiz (DuoGame)**: Practice CS & Python fundamentals with XP points and hearts persisted in SQLite.

## Quick Start

```bash
# Start the web application on http://127.0.0.1:8000
python3 main.py web

# Or run the interactive terminal edition
python3 main.py
```

## Optional: Enable Live Gemini AI

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Add your `GEMINI_API_KEY` inside `.env` (or configure it directly from **Settings** in the web UI).

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
