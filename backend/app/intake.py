"""Saves each event and answers at once. All real work happens in the engine.

Because saving is separate from working, no event is lost while the engine is
stopped: it finds them in the database when it starts again.
"""

from __future__ import annotations

import asyncio
import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .storage.db import INTAKE_LOCK, Database
from .storage.models import Event, Run


class Intake:
    def __init__(self, database: Database, city_url: str):
        self._database, self._city_url = database, city_url
        self._one_at_a_time = asyncio.Lock()

    async def receive(self, event: dict) -> bool:
        """Returns False if we already had this event."""
        async with self._one_at_a_time, self._database.session() as session:
            await self._database.lock(session, INTAKE_LOCK)
            run = await self._run_of(session, event)
            saved = await save_event(session, run.id, event)
            await session.commit()
        return saved

    async def _run_of(self, session: AsyncSession, event: dict) -> Run:
        query = select(Run).where(Run.city_url == self._city_url, Run.city_run_id == event["run_id"]).order_by(Run.id.desc())
        run = await session.scalar(query.limit(1))
        if run and event["kind"] == "BANK_JOINED" and await self._is_new_run(session, run, event):
            run.status = "ENDED"  # a new container counts from R-1 again
            run = None
        if run is None:
            run = Run(city_url=self._city_url, city_run_id=event["run_id"], clock_city=event["at"], clock_real=time.time())
            session.add(run)
            await session.flush()
        return run

    @staticmethod
    async def _is_new_run(session: AsyncSession, run: Run, event: dict) -> bool:
        """Tokens belong to one run only, so a different token means a different run."""
        joined = await session.scalars(select(Event).where(Event.run_id == run.id, Event.kind == "BANK_JOINED"))
        tokens = {e.payload["bank"]: e.payload["token"] for e in joined}
        if event["bank"] in tokens:
            return tokens[event["bank"]] != event["token"]
        return run.status != "JOINING"


async def save_event(session: AsyncSession, run_id: int, event: dict) -> bool:
    try:
        async with session.begin_nested():
            session.add(Event(run_id=run_id, n=event["n"], kind=event["kind"], payload=event))
        return True
    except IntegrityError:
        return False
