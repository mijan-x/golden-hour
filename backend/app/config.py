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
    anthropic_key: str
    model: str


def _async_url(url: str) -> str:
    """Hosting providers give postgres:// URLs. SQLAlchemy needs the async driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url.removeprefix(prefix).replace("sslmode=", "ssl=")
    return url


@lru_cache
def settings() -> Settings:
    load_dotenv(REPOSITORY / ".env")
    default_database = f"sqlite+aiosqlite:///{REPOSITORY / 'data' / 'golden_hour.db'}"
    return Settings(
        city_url=os.environ.get("CITY_URL", "http://localhost:12027").rstrip("/"),
        city_key=os.environ.get("CITY_KEY", ""),
        database_url=_async_url(os.environ.get("DATABASE_URL", "") or default_database),
        anthropic_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        model=os.environ.get("LLM_MODEL", "claude-haiku-5-5"),
    )
