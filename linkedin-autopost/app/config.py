"""Configuração lida de variáveis de ambiente (ou do arquivo .env local)."""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Config:
    gemini_api_key: str
    telegram_token: str
    telegram_chat_id: str
    linkedin_token: str
    linkedin_person_id: str
    linkedin_token_expires_at: str
    linkedin_version: str
    github_username: str
    post_days: list[int]
    generate_hour: int
    timezone: str
    dry_run: bool
    data_dir: Path
    profile_path: Path


def load() -> Config:
    days = [WEEKDAYS[d.strip().lower()] for d in _get("POST_DAYS", "mon,thu").split(",") if d.strip()]
    return Config(
        gemini_api_key=_get("GEMINI_API_KEY"),
        telegram_token=_get("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_get("TELEGRAM_CHAT_ID"),
        linkedin_token=_get("LINKEDIN_ACCESS_TOKEN"),
        linkedin_person_id=_get("LINKEDIN_PERSON_ID"),
        linkedin_token_expires_at=_get("LINKEDIN_TOKEN_EXPIRES_AT"),
        linkedin_version=_get("LINKEDIN_VERSION", "202610"),
        github_username=_get("GITHUB_USERNAME"),
        post_days=days,
        generate_hour=int(_get("GENERATE_HOUR", "8")),
        timezone=_get("TIMEZONE", "America/Sao_Paulo"),
        dry_run=_get("DRY_RUN", "false").lower() in ("1", "true", "yes", "sim"),
        data_dir=Path(_get("DATA_DIR", str(ROOT / "data"))),
        profile_path=ROOT / "perfil.md",
    )
