"""What every case workflow needs: one case, one database session, one city."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..ai.answers import Answerer
from ..ai.library import Library
from ..ai.llm import Llm, Subject
from ..ai.reader import Reader
from ..city import clock
from ..city.client import CityClient
from ..policy.rules import PolicyBook
from ..storage.db import Database
from ..storage.models import Action, Case, Freeze, Message, Run
from .recorder import record

WAITING = ("PLANNED", "SENT", "UNKNOWN")
HOLDING = ("STARTING", "ACTIVE", "UNDER_REVIEW")
BANK_OF_PREFIX = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}


def bank_of(account: str) -> str:
    return BANK_OF_PREFIX.get(account[:2], "")


@dataclass
class Services:
    database: Database
    http: httpx.AsyncClient
    llm: Llm
    library: Library
    reader: Reader
    answerer: Answerer


@dataclass
class Work:
    services: Services
    session: AsyncSession
    run: Run
    city: CityClient
    case: Case

    @property
    def policy(self) -> PolicyBook:
        return PolicyBook.for_run(self.run.policy_changes)

    @property
    def now(self) -> datetime:
        return clock.now(self.run)

    @property
    def minutes_open(self) -> float:
        return (self.now - clock.parse(self.case.opened_at)).total_seconds() / 60

    @property
    def minutes_left(self) -> float:
        return clock.minutes_left(self.run)

    @property
    def subject(self) -> Subject:
        return Subject(self.run.id, None, self.case.id)

    # Facts: small findings that must survive a restart

    def fact(self, name: str, default: Any = None) -> Any:
        return self.case.facts.get(name, default)

    def remember(self, name: str, value: Any) -> None:
        self.case.facts[name] = value

    def remember_in(self, name: str, key: str, value: Any) -> None:
        self.case.facts[name] = {**self.case.facts.get(name, {}), key: value}

    def note(self, kind: str, title: str, **detail: Any) -> None:
        record(self.session, self.run, kind, title, case_id=self.case.id, **detail)

    def note_once(self, mark: str, kind: str, title: str, **detail: Any) -> None:
        """Record a finding only when it changes, so that the story stays readable."""
        if self.fact("noted", {}).get(kind + mark) != title:
            self.remember_in("noted", kind + mark, title)
            self.note(kind, title, **detail)

    def involve(self, *banks: str) -> None:
        for bank in banks:
            if bank in BANK_OF_PREFIX.values() and bank not in self.case.banks:
                self.case.banks.append(bank)

    async def save(self) -> None:
        await self.session.commit()

    async def actions(self, *statuses: str) -> list[Action]:
        query = select(Action).where(Action.case_id == self.case.id).order_by(Action.id)
        if statuses:
            query = query.where(Action.status.in_(statuses))
        return list(await self.session.scalars(query))

    async def freezes(self) -> list[Freeze]:
        return list(await self.session.scalars(select(Freeze).where(Freeze.case_id == self.case.id).order_by(Freeze.id)))

    async def messages(self) -> list[Message]:
        query = select(Message).where(Message.case_id == self.case.id).order_by(Message.id)
        return list(await self.session.scalars(query))

    # Evidence

    @property
    def statements(self) -> list[dict]:
        return self.fact("statements", [])

    def statement_ids(self, *kinds: str) -> list[str]:
        return [s["id"] for s in self.statements if s["info"] != "POLICE_REPORT" and (not kinds or s["info"] in kinds)]

    def police_files(self) -> list[str]:
        return [f for s in self.statements if s["info"] == "POLICE_REPORT" and s.get("matches") for f in s["files"]]
