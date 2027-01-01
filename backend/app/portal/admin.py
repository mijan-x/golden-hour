"""The admin panel: banks, activity, failures and cost."""

from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, update

from ..storage.models import Bank, Case, EngineLease, Event, Freeze, LlmCall, Message, Run, Step, User
from .auth import Admin, Session
from .cases import latest_run

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/banks")
async def banks(who: Admin, session: Session) -> list[dict]:
    people = list(await session.scalars(select(User).where(User.role == "OFFICER").order_by(User.id)))
    run = await session.get(Run, await latest_run(session))
    connected = {bank for bank, state in (run.banks if run else {}).items() if state["connected"]}
    return [{
        "id": bank.id, "name": bank.name, "status": bank.status, "connected_in_latest_run": bank.id in connected,
        "officers": [{"id": p.id, "name": p.name, "email": p.email, "approved": p.approved} for p in people if p.bank == bank.id],
    } for bank in await session.scalars(select(Bank).order_by(Bank.name))]


@router.post("/banks/{bank_id}/{action}")
async def change_bank(bank_id: str, action: str, who: Admin, session: Session) -> dict:
    """`approve` also lets in the officers who are waiting. `suspend` closes the portal only, never the AI's work."""
    bank = await session.get(Bank, bank_id)
    if bank is None or action not in {"approve", "suspend"}:
        raise HTTPException(404, "There is no such bank or action")
    if action == "approve":
        bank.status = "APPROVED"
        await session.execute(update(User).where(User.bank == bank_id).values(approved=True))
    else:
        bank.status = "SUSPENDED"
    await session.commit()
    return {"id": bank.id, "status": bank.status}


@router.get("/overview")
async def overview(who: Admin, session: Session, run_id: int | None = None) -> dict:
    run = await session.get(Run, run_id or await latest_run(session))
    engine_running = (await session.get_one(EngineLease, 1)).until > time.time()
    if run is None:
        return {"run": None, "engine_running": engine_running}
    waiting = await session.scalar(select(func.count(Event.id)).where(Event.run_id == run.id, Event.processed_at.is_(None)))
    cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
    freezes = list(await session.scalars(select(Freeze).where(Freeze.run_id == run.id)))
    calls = list(await session.scalars(select(LlmCall).where(LlmCall.run_id == run.id)))
    recoveries = await session.scalars(select(Step).where(Step.run_id == run.id, Step.kind == "RECOVERY", Step.case_id.is_(None)).order_by(Step.id))
    outcomes: dict[str, int] = {}
    for case in cases:
        outcomes[case.outcome or case.status] = outcomes.get(case.outcome or case.status, 0) + 1
    purposes: dict[str, dict] = {}
    for call in calls:
        row = purposes.setdefault(call.purpose, {"calls": 0, "cost_usd": 0.0, "failed": 0})
        row["calls"] += 1
        row["cost_usd"] += call.cost_usd
        row["failed"] += not call.ok
    holding = [f for f in freezes if f.status in {"ACTIVE", "UNDER_REVIEW", "STARTING"}]
    return {
        "run": {"id": run.id, "run": run.city_run_id, "status": run.status, "ends_at": run.ends_at},
        "engine_running": engine_running, "events_waiting": waiting,
        "messages": await session.scalar(select(func.count(Message.id)).where(Message.run_id == run.id)),
        "cases": len(cases), "outcomes": outcomes,
        "stolen": sum(p["amount"] for c in cases if c.outcome != "DUPLICATE" for p in c.facts.get("stolen", [])),
        "frozen": sum(f.amount for f in holding), "released": sum(f.amount for f in freezes if f.status == "RELEASED"),
        "by_bank": {bank: sum(f.amount for f in holding if f.bank == bank) for bank in sorted({f.bank for f in holding})},
        "llm_cost_usd": round(sum(c.cost_usd for c in calls), 6), "llm_calls": len(calls), "llm_by_purpose": purposes,
        "recoveries": [{"time": s.city_time, "title": s.title, **s.detail} for s in recoveries],
    }


@router.get("/problems")
async def problems(who: Admin, session: Session, run_id: int | None = None) -> dict:
    """What failed, and what is still waiting to be done again."""
    run = run_id or await latest_run(session)
    steps = await session.scalars(select(Step).where(Step.run_id == run, Step.kind == "PROBLEM").order_by(Step.id.desc()).limit(200))
    stuck = await session.scalars(select(Event).where(Event.run_id == run, Event.error.is_not(None)).order_by(Event.n))
    calls = await session.scalars(select(LlmCall).where(LlmCall.run_id == run, LlmCall.ok.is_(False)).order_by(LlmCall.id.desc()).limit(50))
    return {
        "actions": [{"time": s.city_time, "case_id": s.case_id, "title": s.title, "error": s.detail.get("error")} for s in steps],
        "events_waiting": [{"n": e.n, "kind": e.kind, "error": e.error} for e in stuck],
        "llm_failures": [{"purpose": c.purpose, "at": c.created_at, "case_id": c.case_id} for c in calls],
    }
