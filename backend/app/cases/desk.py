"""The front desk: reads each new message and decides where it belongs."""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..banks import bank_of
from ..city import clock
from ..city.client import CityClient, CityError
from ..storage.models import Case, Message, Notice, Run
from .recorder import record
from .release import frozen_accounts
from .theft import case_by_description, case_for_payments, find_payments, payment_facts
from .wording import say
from .work import Services


class Desk:
    def __init__(self, services: Services, run_id: int, city: CityClient):
        self._services, self._run_id, self._city = services, run_id, city
        self._routing = asyncio.Lock()  # two reports of one theft must not open two cases

    async def handle(self, message_id: int) -> int | None:
        """Returns the case that the message now belongs to, if any."""
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            message = await session.get_one(Message, message_id)
            if message.reply is not None:
                return None
            if message.case_id is not None:
                return message.case_id
            if message.reading is None:
                await self._read(session, run, message)
            async with self._routing:
                return await self._route(session, run, message)

    async def _read(self, session: AsyncSession, run: Run, message: Message) -> None:
        pdfs = [await self._city.file(f["url"]) for f in message.attachments]
        message.reading = await self._services.reader.read_message(message, pdfs)
        record(
            session, run, "READ", message.reading["summary"], message_id=message.id, text=message.text,
            translation=message.reading.get("translation"), understood_as=message.reading["intent"], story=message.reading["story"], unsure=message.reading["unsure"],
            files=[f["id"] for f in message.attachments],
        )
        await session.commit()

    async def _route(self, session: AsyncSession, run: Run, message: Message) -> int | None:
        reading = message.reading
        intent = reading["intent"]
        if intent == "THEFT" or (intent == "DISPUTE" and reading["story"] != "DISPUTE"):
            return await self._report_theft(session, run, message)
        if intent == "RELEASE":
            return await self._ask_release(session, run, message)
        if intent == "DISPUTE":
            await self._reply(session, run, message, say("dispute", reading["language"]), "A quarrel over goods is not theft, so no money is frozen", documents=["CN-03"])
        elif intent == "SPAM":
            await self._reply(session, run, message, say("spam", reading["language"]), "A greeting, thanks or advertising. It asks for nothing")
        else:
            await self._answer_question(session, run, message)
        return None

    # Thefts

    async def _report_theft(self, session: AsyncSession, run: Run, message: Message) -> int | None:
        found = await find_payments(self._city, message, [], clock.now(run))
        refs = {p["ref"] for p in found["payments"]}
        reading = message.reading
        if not refs and reading["about_someone_else"] and reading["asks_for_private_details"]:
            reason = "The caller names no payment and asks for details of another person's account. They may only hear that we have the report"
            await self._reply(session, run, message, say("other_owner", reading["language"]), reason, documents=["CN-02"])
            return None
        if refs:
            case = await case_for_payments(session, run.id, refs)
        else:
            case = await case_by_description(session, run.id, message) or await self._open_case_of(session, run, message)
        if case and case.status != "CLOSED":
            await self._city.add_message(case.city_id, message.city_id)
            message.case_id = case.id
            record(session, run, "MESSAGE", "Another message about the same theft joined this case", case_id=case.id, message_id=message.id, evidence=sorted(refs))
            await session.commit()
            return case.id
        return await self._open_case(session, run, message, "THEFT", payment_facts(found))

    async def _open_case_of(self, session: AsyncSession, run: Run, message: Message) -> Case | None:
        """A theft case this customer already has, for a second message that names no payment."""
        query = select(Message).join(Case, Message.case_id == Case.id).where(
            Message.run_id == run.id, Message.id != message.id, Case.kind == "THEFT", Case.status != "CLOSED"
        )
        for other in await session.scalars(query):
            if other.customer["id"] == message.customer["id"]:
                return await session.get(Case, other.case_id)
        return None

    # Releases

    async def _ask_release(self, session: AsyncSession, run: Run, message: Message) -> int | None:
        own, named = message.customer["accounts"], message.reading["account_ids"]
        others = [a for a in named if a not in own]
        frozen = await frozen_accounts(self._city, [a for a in named if a in own] or own)
        if not frozen and others:
            try:
                frozen = await frozen_accounts(self._city, others)
            except CityError as error:
                if error.code != "ACCOUNT_NOT_FOUND":
                    raise
            if not frozen:  # don't reveal whether somebody else's account is frozen
                await self._reply(session, run, message, say("private", message.reading["language"]), "The caller asks about an account they don't own", documents=["CN-02"])
                return None
        if not frozen:
            await self._reply(session, run, message, say("no_freeze", message.reading["language"]), "None of the caller's accounts has a freeze", evidence=own)
            return None
        return await self._open_case(session, run, message, "RELEASE", {"account": frozen[0]["account_id"]})

    async def _open_case(self, session: AsyncSession, run: Run, message: Message, kind: str, facts: dict) -> int:
        city_id = await self._city.open_case(message.city_id)
        case = await session.scalar(select(Case).where(Case.run_id == run.id, Case.city_id == city_id))
        if case is None:
            case = Case(
                run_id=run.id, city_id=city_id, kind=kind, facts=facts, banks=[message.bank],
                opened_at=clock.now(run).isoformat(timespec="seconds"),
            )
            session.add(case)
            await session.flush()
            record(session, run, "OPENED", message.reading["summary"], case_id=case.id, message_id=message.id, text=message.text, unsure=message.reading["unsure"])
        message.case_id = case.id
        await session.commit()
        return case.id

    # Everything that needs no case

    async def _answer_question(self, session: AsyncSession, run: Run, message: Message) -> None:
        reading, own = message.reading, message.customer["accounts"]
        others = [a for a in reading["account_ids"] if a not in own]
        if reading["asks_for_private_details"] and (others or reading["about_someone_else"]):
            await self._reply(session, run, message, say("private", reading["language"]), "The caller asks for private details of another person's account", documents=["CN-02"])
            return
        facts = []
        for account in own:
            found = await self._city.account(account)
            facts.append({
                "account": account, "bank": bank_of(account), "type": found["type"], "balance": found.get("balance"),
                "freezes": [{"amount": f["amount"], "status": f["status"]} for f in found.get("freezes", [])],
            })
        written = await session.scalars(select(Notice).where(Notice.bank == message.bank).order_by(Notice.updated_at.desc()))
        notices = [{"id": f"NOTICE-{n.id}", "text": n.text} for n in written]
        answer = await self._services.answerer.answer(message, reading, facts, notices, clock.now(run).strftime("%A %d %B %Y, %H:%M"))
        unsure = [] if answer["could_answer"] else ["Our documents don't answer this, and we said so"]
        await self._reply(session, run, message, answer["answer"], "An ordinary question, so no case is needed", documents=answer["sources"], unsure=unsure)

    async def _reply(self, session: AsyncSession, run: Run, message: Message, text: str, reason: str, **detail) -> None:
        await self._city.reply(message.city_id, text)
        message.reply = text
        record(session, run, "REPLIED", "Answered without a case", message_id=message.id, reason=reason, message_to_caller=text, **detail)
        await session.commit()
