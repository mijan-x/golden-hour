"""Settings, read from the environment or the .env file at the repository root."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

REPOSITORY = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    city_url: str
    city_key: str
    database_url: str
    run_engine: bool
    cerebras_key: str
    model: str
    admin_email: str
    admin_password: str


def _async_url(url: str) -> str:
    """Supabase gives postgresql:// URLs. SQLAlchemy needs the async driver in the name."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


@lru_cache
def settings() -> Settings:
    load_dotenv(REPOSITORY / ".env")
    default_database = f"sqlite+aiosqlite:///{REPOSITORY / 'data' / 'golden_hour.db'}"
    return Settings(
        city_url=os.environ.get("CITY_URL", "http://localhost:12027").rstrip("/"),
        city_key=os.environ.get("CITY_KEY", ""),
        database_url=_async_url(os.environ.get("DATABASE_URL", "").strip() or default_database),
        # On Vercel the engine is a daemon of its own. On a laptop one process does both.
        run_engine=os.environ.get("RUN_ENGINE", "0" if os.environ.get("VERCEL") else "1") == "1",
        cerebras_key=os.environ.get("CEREBRAS_API_KEY", ""),
        model=os.environ.get("LLM_MODEL", "qwen-3.8-27b"),
        admin_email=os.environ.get("ADMIN_EMAIL", ""),
        admin_password=os.environ.get("ADMIN_PASSWORD", ""),
    )
