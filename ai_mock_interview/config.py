"""Configuration management for AI Mock Interview."""

from dataclasses import dataclass
from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


def load_dotenv(env_path: Path = ENV_FILE) -> None:
    """Load key=value pairs from a .env file into os.environ if not already set."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def save_env_value(key: str, value: str, env_path: Path = ENV_FILE) -> None:
    """Persist or update a key=value entry in the .env file and os.environ."""
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updated = False
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            existing_key, _, _ = stripped.partition("=")
            if existing_key.strip() == key:
                new_lines.append(f"{key}={value}")
                updated = True
                continue
        new_lines.append(line)

    if not updated:
        new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.environ[key] = value


@dataclass
class Settings:
    """Application settings resolved from environment variables."""

    gemini_api_key: str
    gemini_model: str
    user_email: str
    user_name: str
    db_path: Path

    @property
    def has_api_key(self) -> bool:
        return bool(self.gemini_api_key.strip())


def get_settings() -> Settings:
    """Load .env and return current application settings."""
    load_dotenv()
    raw_db = os.environ.get("DB_PATH", "ai_mock_interview.db")
    db_path = Path(raw_db)
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    return Settings(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        user_email=os.environ.get("USER_EMAIL", "candidate@local.dev").strip() or "candidate@local.dev",
        user_name=os.environ.get("USER_NAME", "Candidate").strip() or "Candidate",
        db_path=db_path,
    )
