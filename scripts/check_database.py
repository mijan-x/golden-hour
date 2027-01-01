"""Check a database address and create our tables in it."""

import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import async_url  # noqa: E402
from app.storage.db import Database  # noqa: E402
from app.storage.models import Run  # noqa: E402


async def problem_with(address: str) -> str | None:
    """Create our tables and read one. The answer is None when everything works."""
    database = Database(async_url(address))
    try:
        await database.create_tables()
        async with database.session() as session:
            await session.scalar(select(func.count(Run.id)))
    except SQLAlchemyError as error:
        return str(error.__cause__ or error).strip().splitlines()[0]
    finally:
        await database.close()
    return None
