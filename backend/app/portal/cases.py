"""Cases, freezes and runs, for both the admin and the banks."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..cases.work import bank_of
from ..privacy import hide_phones
from ..storage.models import Case, CaseLink, Correction, Freeze, LlmCall, Message, Run, Step
from .auth import AnyViewer, Officer, Session, Viewer
from .views import show_case, show_freeze, show_map, show_step

router = APIRouter(prefix="/api", tags=["Cases"])


async def latest_run(session: AsyncSession) -> int:
    return await session.scalar(select(func.max(Run.id))) or 0


@router.get("/runs")
async def runs(who: AnyViewer, session: Session) -> list[dict]:
    """Newest first. Pages show the newest run unless the person picks another."""
    found = await session.scalars(select(Run).order_by(Run.id.desc()))
    return [{"id": r.id, "run": r.city_run_id, "status": r.status, "started": r.created_at, "ends_at": r.ends_at} for r in found]


@router.get("/cases")
async def cases(who: AnyViewer, session: Session, run_id: int | None = None) -> list[dict]:
    query = select(Case).where(Case.run_id == (run_id or await latest_run(session))).order_by(Case.id.desc())
    visible = [case for case in await session.scalars(query) if can_see(case, who)]
    return await _summaries(session, visible, who)


@router.get("/cases/{case_id}")
async def case_detail(case_id: int, who: AnyViewer, session: Session) -> dict:
    case = await _visible_case(session, case_id, who)
    messages = list(await session.scalars(select(Message).where(Message.case_id == case.id).order_by(Message.id)))
    message_ids = [m.id for m in messages]
    steps = await session.scalars(select(Step).where(or_(Step.case_id == case.id, Step.message_id.in_(message_ids))).order_by(Step.id))
    freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id).order_by(Freeze.id)))
    corrections = await session.scalars(select(Correction).where(Correction.case_id == case.id).order_by(Correction.id))
    caller_bank = messages[0].bank if messages else None
    is_callers_bank = who.is_admin or caller_bank == who.bank
    return {
        **(await _summaries(session, [case], who))[0],
        "steps": [show_step(step, who, caller_bank) for step in steps],
        "freezes": [show_freeze(freeze, who, case) for freeze in freezes],
        "map": show_map(case, freezes, who),
        "linked": await _linked(session, case, who),
        "message_to_caller": case.message_to_caller if is_callers_bank else None,
        "report_to_bank": show_case_text(case.report_to_bank, who),
        "corrections": [_show_correction(c) for c in corrections if who.is_admin or c.bank == who.bank],
    }


@router.get("/freezes")
async def freezes(who: AnyViewer, session: Session, run_id: int | None = None) -> list[dict]:
    """A bank sees freezes in its own accounts, and in cases that its customers reported."""
    query = select(Freeze, Case).join(Case, Freeze.case_id == Case.id).where(Freeze.run_id == (run_id or await latest_run(session)))
    rows = (await session.execute(query.order_by(Freeze.id.desc()))).all()
    return [show_freeze(freeze, who, case) for freeze, case in rows if can_see(case, who)]


@router.get("/messages")
async def messages(who: AnyViewer, session: Session, run_id: int | None = None) -> list[dict]:
    """Messages that were answered without a case."""
    query = select(Message).where(Message.run_id == (run_id or await latest_run(session)), Message.case_id.is_(None))
    if not who.is_admin:
        query = query.where(Message.bank == who.bank)
    found = list(await session.scalars(query.order_by(Message.id.desc())))
    steps = defaultdict(list)
    for step in await session.scalars(select(Step).where(Step.message_id.in_([m.id for m in found])).order_by(Step.id)):
        steps[step.message_id].append(show_step(step, who, who.bank))
    return [{
        "id": m.id, "message": m.city_id, "at": m.at, "bank": m.bank, "text": hide_phones(m.text), "reply": m.reply,
        "summary": (m.reading or {}).get("summary"), "steps": steps[m.id],
    } for m in found]


class NewCorrection(BaseModel):
    account: str
    should_be: str = Field(pattern="^(INNOCENT|INVOLVED)$")
    reason: str = Field(min_length=5, max_length=500)


@router.post("/cases/{case_id}/corrections", status_code=201)
async def correct(case_id: int, form: NewCorrection, who: Officer, session: Session) -> dict:
    """An officer says that our view of an account was wrong. Later cases will use it."""
    case = await _visible_case(session, case_id, who)
    if bank_of(form.account) != who.bank:
        raise HTTPException(403, "You can only correct decisions about your own bank's accounts")
    steps = await session.scalars(select(Step).where(Step.case_id == case.id, Step.kind.in_(["ASSESSMENT", "DECISION"])).order_by(Step.id.desc()))
    judged = next((s.detail for s in steps if s.detail.get("account") == form.account and "signals" in s.detail), None)
    if judged is None:
        raise HTTPException(404, "We made no decision about this account in this case")
    correction = Correction(
        bank=who.bank, case_id=case.id, account_id=form.account, account_type=judged.get("account_type", ""), signals=judged["signals"],
        should_be=form.should_be, reason=hide_phones(form.reason), written_by=who.name,
    )
    session.add(correction)
    await session.commit()
    return _show_correction(correction)


@router.get("/corrections")
async def corrections(who: AnyViewer, session: Session) -> list[dict]:
    query = select(Correction).order_by(Correction.id.desc())
    if not who.is_admin:
        query = query.where(Correction.bank == who.bank)
    return [_show_correction(c) for c in await session.scalars(query)]


def can_see(case: Case, who: Viewer) -> bool:
    return who.is_admin or who.bank in case.banks


def show_case_text(text: str | None, who: Viewer) -> str | None:
    """The report gives reasons about every account, so a bank gets only the lines it may read."""
    if text is None or who.is_admin:
        return text
    prefixes = {"BCB": "BC-", "DOEL": "DW-", "NEON": "NB-", "OHB": "OH-", "SKY": "SK-"}
    others = [prefix for bank, prefix in prefixes.items() if bank != who.bank]
    return "\n".join(line for line in text.splitlines() if not any(prefix in line for prefix in others))


async def _visible_case(session: AsyncSession, case_id: int, who: Viewer) -> Case:
    case = await session.get(Case, case_id)
    if case is None or not can_see(case, who):
        raise HTTPException(404, "There is no such case")  # the same answer, so nothing leaks
    return case


async def _summaries(session: AsyncSession, found: list[Case], who: Viewer) -> list[dict]:
    ids = [case.id for case in found]
    freezes, first, cost = defaultdict(list), {}, defaultdict(float)
    for freeze in await session.scalars(select(Freeze).where(Freeze.case_id.in_(ids))):
        freezes[freeze.case_id].append(freeze)
    case_of = {}
    for message in await session.scalars(select(Message).where(Message.case_id.in_(ids)).order_by(Message.id)):
        first.setdefault(message.case_id, message)
        case_of[message.id] = message.case_id
    calls = select(LlmCall).where(or_(LlmCall.case_id.in_(ids), LlmCall.message_id.in_(case_of)))
    for call in await session.scalars(calls):
        cost[call.case_id or case_of[call.message_id]] += call.cost_usd
    return [show_case(case, freezes[case.id], first.get(case.id), cost[case.id], who) for case in found]


async def _linked(session: AsyncSession, case: Case, who: Viewer) -> list[dict]:
    links = await session.scalars(select(CaseLink).where(or_(CaseLink.case_id == case.id, CaseLink.other_id == case.id)))
    found = []
    for link in links:
        if not who.is_admin and bank_of(link.account_id) != who.bank:
            continue  # the shared account belongs to another bank
        other = await session.get_one(Case, link.other_id if link.case_id == case.id else link.case_id)
        if can_see(other, who):
            found.append({"id": other.id, "case": other.city_id, "account": link.account_id, "outcome": other.outcome})
    return found


def _show_correction(c: Correction) -> dict:
    return {
        "id": c.id, "case_id": c.case_id, "bank": c.bank, "account": c.account_id, "should_be": c.should_be,
        "reason": c.reason, "written_by": c.written_by, "at": c.created_at,
    }
