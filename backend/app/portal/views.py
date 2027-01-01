"""Decides what each bank may see of a case that crosses two banks.

The rule: a bank sees everything about its own accounts and its own customers.
About other banks it sees only what it needs to act and to follow the money:
the path, the amounts, our verdict and the evidence ids. It never sees another
bank's full account numbers, a customer's words or an account's behaviour.
"""

from __future__ import annotations

import re
from typing import Any

from ..banks import bank_of
from ..privacy import mask_account
from ..storage.models import Case, Freeze, Message, Step
from .auth import Viewer

_ACCOUNT = re.compile(r"\b(?:BC|DW|NB|OH|SK)-\d{3,}\b")
# Steps that repeat a caller's own words. Other banks see that they happened.
CALLER_STEPS = {
    "READ": "The caller's bank received a message",
    "OPENED": "A case was opened from a customer's report",
    "STATEMENT": "The caller gave a statement",
    "CHECK": "A check was made on the caller's papers or identity",
    "MESSAGE": "Another message joined this case",
    "REPLIED": "The caller was answered",
}
CALLER_FIELDS = {"text", "translation", "message_to_caller", "reading"}
ACCOUNT_FIELDS = {"against_account", "for_account", "signals", "account_type", "reason", "rejected_options"}


def hide_other_accounts(value: Any, viewer: Viewer) -> Any:
    if viewer.is_admin:
        return value
    if isinstance(value, str):
        return _ACCOUNT.sub(lambda m: m.group() if bank_of(m.group()) == viewer.bank else mask_account(m.group()), value)
    if isinstance(value, dict):
        return {hide_other_accounts(k, viewer): hide_other_accounts(v, viewer) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_other_accounts(item, viewer) for item in value]
    return value


def show_step(step: Step, viewer: Viewer, caller_bank: str | None) -> dict:
    title, detail = step.title, dict(step.detail)
    if not viewer.is_admin and caller_bank != viewer.bank:
        detail = {k: v for k, v in detail.items() if k not in CALLER_FIELDS}
        if step.kind in CALLER_STEPS:
            title, detail = CALLER_STEPS[step.kind], {"evidence": detail.get("evidence", [])}
    account = detail.get("account")
    if not viewer.is_admin and account and bank_of(account) != viewer.bank:
        detail = {k: v for k, v in detail.items() if k not in ACCOUNT_FIELDS}
        detail["hidden"] = "The reasons concern another bank's customer, so only that bank sees them"
    shown = {"id": step.id, "time": step.city_time, "kind": step.kind, "title": title, "detail": detail}
    return hide_other_accounts(shown, viewer)


def show_freeze(freeze: Freeze, viewer: Viewer, case: Case | None = None) -> dict:
    return hide_other_accounts({
        "freeze_id": freeze.city_id, "case_id": freeze.case_id, "case": case.city_id if case else None,
        "account": freeze.account_id, "bank": freeze.bank, "amount": freeze.amount, "kind": freeze.kind, "status": freeze.status,
        "document": freeze.basis, "started_at": freeze.started_at, "expires_at": freeze.expires_at, "evidence": freeze.evidence,
    }, viewer)


def show_case(case: Case, freezes: list[Freeze], first: Message | None, cost: float, viewer: Viewer) -> dict:
    """One line in the list of cases."""
    facts, accounts = case.facts, case.facts.get("map", {}).get("accounts", {})
    holding = [f for f in freezes if f.status in {"ACTIVE", "UNDER_REVIEW", "STARTING"}]
    frozen = sum(f.amount for f in holding)
    loose = sum(a["remaining"] for a in accounts.values() if a["verdict"] == "INVOLVED") - frozen
    is_open = case.status == "INVESTIGATING"
    own_caller = viewer.is_admin or (first is not None and first.bank == viewer.bank)
    unsure = bool(facts.get("found_unsure")) or any(a["verdict"] == "UNSURE" for a in accounts.values())
    summary = (first.reading or {}).get("summary") if first else None
    return hide_other_accounts({
        "id": case.id, "case": case.city_id, "run_id": case.run_id, "kind": case.kind, "status": case.status, "outcome": case.outcome,
        "opened_at": case.opened_at, "closed_at": case.closed_at, "banks": case.banks,
        "summary": summary if own_caller else CALLER_STEPS["OPENED"],
        "stolen": sum(p["amount"] for p in facts.get("stolen", [])), "frozen": frozen,
        "cashed_out": facts.get("map", {}).get("cashed_out", 0),
        "urgent": is_open and (loose >= 100 or any(f.kind == "TEMPORARY" or f.status == "UNDER_REVIEW" for f in holding)),
        "unsure": unsure, "llm_cost_usd": round(cost, 6),
    }, viewer)


def show_map(case: Case, freezes: list[Freeze], viewer: Viewer) -> dict:
    """What the money map draws. Every flow has a time, so the page can replay it."""
    found = case.facts.get("map", {})
    accounts = {
        account: {**info, "frozen": sum(f.amount for f in freezes if f.account_id == account and f.status in {"ACTIVE", "UNDER_REVIEW", "STARTING"})}
        for account, info in found.get("accounts", {}).items()
    }
    for payment in case.facts.get("stolen", []):
        accounts.setdefault(payment["from_account"], {"bank": payment["from_bank"], "verdict": "VICTIM", "score": 0, "remaining": 0, "frozen": 0})
    flows = [{k: f[k] for k in ("ref", "at", "amount", "from_account", "to_account", "to_bank")} for f in found.get("flows", [])]
    return hide_other_accounts({"accounts": accounts, "flows": flows, "cashed_out": found.get("cashed_out", 0)}, viewer)
