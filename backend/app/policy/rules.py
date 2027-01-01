"""The banks' freeze and release rules, as data.

rules.json was prepared from the bank documents before any run and checked by
hand. A RULE_CHANGE replaces a bank's rules for one run only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from datetime import datetime, time
from functools import lru_cache
from pathlib import Path

RULES_FILE = Path(__file__).with_name("rules.json")

# Rough city minutes until each kind of evidence can be in hand.
WAIT_MINUTES = {"TRACE": 0, "ACCOUNT_CHECK": 0, "STATEMENT": 5, "APPROVAL": 8, "POLICE_REPORT": 25}


@dataclass(frozen=True)
class FreezeRule:
    document: str
    kind: str  # PERMANENT or TEMPORARY
    evidence: tuple[str, ...]
    effective: str = ""
    max_amount: int | None = None
    max_per_request: int | None = None
    can_repeat: bool = True
    approval_above: int | None = None
    police_report_above: int | None = None
    night_from: str | None = None
    night_to: str | None = None
    lasts_minutes: int | None = None
    confirm_evidence: tuple[str, ...] = ("TRACE",)
    confirm_police_report_above: int | None = None
    quote: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "FreezeRule":
        known = {f.name for f in fields(cls)}
        values = {k: v for k, v in data.items() if k in known and v is not None}
        for name in ("evidence", "confirm_evidence"):
            if name in values:
                values[name] = tuple(values[name])
        return cls(**values)

    def needs(self, amount: int) -> list[str]:
        needed = list(self.evidence)
        if self.police_report_above is not None and amount > self.police_report_above:
            needed.append("POLICE_REPORT")
        if self.approval_above is not None and amount > self.approval_above:
            needed.append("APPROVAL")
        return needed

    def needs_to_confirm(self, amount: int) -> list[str]:
        needed = list(self.confirm_evidence)
        if self.confirm_police_report_above is not None and amount > self.confirm_police_report_above:
            needed.append("POLICE_REPORT")
        return needed

    def channel(self, at: datetime) -> str | None:
        if not self.night_from or not self.night_to:
            return None
        start, end, now = time.fromisoformat(self.night_from), time.fromisoformat(self.night_to), at.time()
        at_night = now >= start or now < end if start > end else start <= now < end
        return "NIGHT" if at_night else None


@dataclass(frozen=True)
class ReleaseRule:
    document: str
    evidence: tuple[str, ...]
    quote: str = ""


@dataclass(frozen=True)
class FreezePlan:
    rule: FreezeRule
    amount: int
    missing: tuple[str, ...]


@dataclass
class PolicyBook:
    """The rules in force for one run."""

    banks: dict = field(default_factory=dict)

    @classmethod
    def for_run(cls, changes: list[dict] | None) -> "PolicyBook":
        banks = json.loads(json.dumps(_base_rules()["banks"]))
        for change in changes or []:
            bank = banks[change["bank"]]
            replaced = change["withdrawn"]
            if change.get("freeze"):
                bank["freeze"] = [r for r in bank["freeze"] if r["document"] != replaced] + change["freeze"]
            if change.get("release"):
                bank["release"] = change["release"]
            elif bank["release"]["document"] == replaced:
                bank["release"]["document"] = change["document"]
        return cls(banks)

    def freeze_rules(self, bank: str) -> list[FreezeRule]:
        return [FreezeRule.from_dict(r) for r in self.banks[bank]["freeze"]]

    def rule_for_document(self, bank: str, document: str | None) -> FreezeRule | None:
        return next((r for r in self.freeze_rules(bank) if r.document == document), None)

    def release_rule(self, bank: str) -> ReleaseRule:
        data = self.banks[bank]["release"]
        return ReleaseRule(data["document"], tuple(data["evidence"]), data.get("quote", ""))

    def ordinary(self, bank: str, account_type: str) -> tuple[int, int] | None:
        """Usual monthly total and largest payment, or None for a business."""
        found = self.banks[bank]["ordinary"].get(account_type.upper())
        return tuple(found) if found else None

    def plan(self, bank: str, amount: int, evidence: set[str], refused: set[str] = frozenset()) -> FreezePlan | None:
        """The quickest rule that allows this freeze. A permanent freeze wins a tie."""
        plans = []
        for rule in self.freeze_rules(bank):
            if rule.document in refused or (rule.max_amount is not None and amount > rule.max_amount):
                continue
            size = min(amount, rule.max_per_request or amount)
            missing = tuple(e for e in rule.needs(size) if e not in evidence)
            plans.append(FreezePlan(rule, size, missing))
        return min(plans, key=_urgency, default=None)


def _urgency(plan: FreezePlan) -> tuple[int, bool]:
    wait = max((WAIT_MINUTES[e] for e in plan.missing), default=0)
    return wait, plan.rule.kind != "PERMANENT"


@lru_cache
def _base_rules() -> dict:
    return json.loads(RULES_FILE.read_text(encoding="utf-8"))


def is_authorised_issuer(issuer: str) -> bool:
    return issuer in _base_rules()["authorised_issuers"]
