"""Connects victims whose money went to the same suspect account."""

from __future__ import annotations

from sqlalchemy import select

from ..storage.models import Case, CaseLink
from .recorder import record
from .work import Work


def suspects(case: Case) -> set[str]:
    accounts = case.facts.get("map", {}).get("accounts", {})
    return {account for account, found in accounts.items() if found["verdict"] == "INVOLVED"}


async def link_cases(work: Work) -> None:
    mine = suspects(work.case)
    if not mine:
        return
    others = await work.session.scalars(
        select(Case).where(Case.run_id == work.run.id, Case.kind == "THEFT", Case.id != work.case.id)
    )
    for other in others:
        if other.outcome == "DUPLICATE":
            continue
        for account in sorted(mine & suspects(other)):
            first, second = sorted((work.case, other), key=lambda case: case.id)
            known = select(CaseLink).where(CaseLink.case_id == first.id, CaseLink.other_id == second.id, CaseLink.account_id == account)
            if await work.session.scalar(known):
                continue
            work.session.add(CaseLink(case_id=first.id, other_id=second.id, account_id=account))
            for case, linked in ((first, second), (second, first)):
                record(
                    work.session, work.run, "LINKED", f"Linked to case {linked.city_id}: money from both victims reached {account}",
                    case_id=case.id, account=account, evidence=[account],
                )
