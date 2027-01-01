"""Makes sure that only one engine works at a time.

During a deployment the old and the new engine run side by side for a moment.
Two engines could freeze the same money twice, so the second one waits.
"""

from __future__ import annotations

import secrets
import time

from sqlalchemy import or_, update

from .storage.db import Database
from .storage.models import EngineLease

LEASE_SECONDS = 10


class Lease:
    def __init__(self, database: Database):
        self._database, self._me = database, secrets.token_hex(8)

    async def hold(self) -> bool:
        """Take the lease, or keep it. False means that another engine has it."""
        now = time.time()
        free = or_(EngineLease.holder == self._me, EngineLease.until < now)
        change = update(EngineLease).where(EngineLease.id == 1, free).values(holder=self._me, until=now + LEASE_SECONDS)
        async with self._database.session() as session:
            result = await session.execute(change)
            await session.commit()
        return result.rowcount == 1

    async def release(self) -> None:
        async with self._database.session() as session:
            await session.execute(update(EngineLease).where(EngineLease.holder == self._me).values(until=0))
            await session.commit()
