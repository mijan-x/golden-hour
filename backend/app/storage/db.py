"""Database engine and sessions: SQLite on a laptop, Supabase Postgres online."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .models import Base, EngineLease

# Supabase publishes the "public" schema through its web API, so our tables live elsewhere.
SCHEMA = "golden_hour"
SETUP_LOCK, INTAKE_LOCK = 7301, 7302


class Database:
    def __init__(self, url: str):
        self.is_postgres = url.startswith("postgresql")
        if self.is_postgres:
            self.engine: AsyncEngine = create_async_engine(
                url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_recycle=300,
                connect_args={"prepare_threshold": None},  # Supabase's transaction pooler can't keep prepared statements
                execution_options={"schema_translate_map": {None: SCHEMA}},
            )
        else:
            self.engine = create_async_engine(url)
            Path(make_url(url).database or ".").parent.mkdir(parents=True, exist_ok=True)
            event.listen(self.engine.sync_engine, "connect", _prepare_sqlite)
        self.session: async_sessionmaker[AsyncSession] = async_sessionmaker(self.engine, expire_on_commit=False)

    async def create_tables(self) -> None:
        async with self.engine.begin() as connection:
            if self.is_postgres:  # the event API and the engine can start at the same moment
                await connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SETUP_LOCK})
                await connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
            await connection.run_sync(Base.metadata.create_all)
        async with self.session() as session:
            if await session.get(EngineLease, 1) is None:
                await self.lock(session, SETUP_LOCK)
                if await session.get(EngineLease, 1) is None:
                    session.add(EngineLease(id=1))
                await session.commit()

    async def lock(self, session: AsyncSession, key: int) -> None:
        """Let one server at a time past this point, until its transaction ends."""
        if self.is_postgres:
            await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})

    async def close(self) -> None:
        await self.engine.dispose()


def _prepare_sqlite(connection, _record) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=10000")
    cursor.close()
