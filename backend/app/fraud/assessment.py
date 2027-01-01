"""Decides how likely it is that an account took part in a theft.

Each signal adds or removes points and says why in plain words, so an officer
can follow and challenge the result. No single signal is enough to freeze.
We chose points over an LLM verdict because the same facts must always give
the same answer, and because we must be able to defend every freeze.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING

from ..city.clock import parse

if TYPE_CHECKING:
    from .tracer import Node

FREEZE_AT = 45
# City Notice 2 asks for only a light check before freezing money that its owner reported:
# waiting can lose it, and a freeze can be undone. Accounts further on, which nobody reported, need more.
REPORTED_FREEZE_AT = 38
INNOCENT_BELOW = 10

# A first payment to a stranger is how these thefts look, but also how an honest first purchase looks
CALLERS_WORD = {"STORY_UNAUTHORISED", "STORY_DECEIVED", "STORY_REPEATED", "NEW_SENDER"}

QUICK = timedelta(minutes=60)
RECENT_SIM_CHANGE = timedelta(days=7)
UNIVERSITY_WORDS = ("university", "college", "semester", "tuition", "বিশ্ববিদ্যালয়", "কলেজ", "সেমিস্টার")


@dataclass
class Signal:
    code: str
    points: int
    reason: str


@dataclass
class Assessment:
    signals: list[Signal] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)
    freeze_at: int = FREEZE_AT

    def add(self, code: str, points: int, reason: str) -> None:
        self.signals.append(Signal(code, points, reason))

    @property
    def codes(self) -> list[str]:
        """Which signals were found. Two accounts with similar codes behaved alike."""
        return sorted({signal.code for signal in self.signals})

    @property
    def score(self) -> int:
        return max(0, min(100, sum(signal.points for signal in self.signals)))

    @property
    def verdict(self) -> str:
        if self.score >= self.freeze_at:
            return "INVOLVED"
        return "INNOCENT" if self.score < INNOCENT_BELOW else "UNSURE"

    @property
    def is_innocent(self) -> bool:
        return self.verdict == "INNOCENT"

    def receipt(self) -> dict:
        ordered = sorted(self.signals, key=lambda signal: -abs(signal.points))
        return {
            "score": self.score,
            "freeze_at": self.freeze_at,
            "verdict": self.verdict,
            "against_account": [vars(s) for s in ordered if s.points > 0],
            "for_account": [vars(s) for s in ordered if s.points <= 0],
            "signals": self.codes,
            "unsure": self.unsure,
        }


@dataclass(frozen=True)
class Context:
    """What is known beyond the account's own record."""

    now: datetime
    ordinary: tuple[int, int] | None  # the bank's usual monthly total and largest payment
    story: str | None = None  # UNAUTHORISED, DECEIVED, DISPUTE, CONFLICT or UNCLEAR. None if nobody reported a theft
    story_repeated: bool = False  # the caller's statement agrees with their first message
    sender_is_suspect: bool = False
    sender_passed_it_on: bool = False  # the suspect sent most of the money on within the hour
    phones_in_trace: frozenset[str] = frozenset()


STORY_POINTS = {
    "UNAUTHORISED": (25, "The owner says they did not make this payment"),
    "DECEIVED": (22, "The owner says they were tricked into paying"),
    "CONFLICT": (-15, "The caller first reported a theft, but their statement sounds like a quarrel over goods"),
    "DISPUTE": (-45, "The caller describes a quarrel over goods or a late delivery, which is not theft"),
}


def assess(node: "Node", context: Context) -> Assessment:
    result = Assessment()
    record, transfers = node.record, node.transfers
    account_type = record.get("type", "").upper()
    handles_strangers = account_type in {"BUSINESS", "AGENT"}
    arrived = min(parse(flow.at) for flow in node.received.values())
    before = [t for t in transfers if parse(t["at"]) < arrived]

    _judge_story(result, node, context)
    _judge_relationship(result, node, before)
    _judge_speed(result, node, handles_strangers)
    _judge_new_senders(result, node, transfers, arrived, handles_strangers)
    _judge_amounts(result, node, transfers, context, account_type)
    _judge_history(result, node, before, account_type)
    _judge_identity(result, record, context)
    if not node.is_connected:
        result.unsure.append("This bank isn't connected, so the owner, balance and older transfers are hidden")
    if result.verdict == "INVOLVED" and {s.code for s in result.signals if s.points > 0} <= CALLERS_WORD:
        result.unsure.append("So far this rests on the caller's word. Nothing in the account's own records points to theft yet")
    return result


def _judge_story(result: Assessment, node: "Node", context: Context) -> None:
    if node.depth == 1 and context.story in STORY_POINTS:
        result.add(f"STORY_{context.story}", *STORY_POINTS[context.story])
        if context.story == "CONFLICT":
            result.unsure.append("The caller's two accounts of what happened don't agree")
        elif context.story != "DISPUTE":
            result.freeze_at = REPORTED_FREEZE_AT
            if context.story_repeated:
                result.add("STORY_REPEATED", 6, "The caller's statement agrees with their first message")
    elif node.depth == 1 and context.story == "UNCLEAR":
        result.unsure.append("The caller hasn't explained clearly how the money left")
    if context.sender_passed_it_on and node.record.get("type", "").upper() not in {"BUSINESS", "AGENT"}:
        result.add("FROM_SUSPECT", 34, "A suspect account passed the stolen money straight on to this one")
    elif context.sender_is_suspect:
        result.add("FROM_SUSPECT", 25, "The money came from an account that we already judge to be involved")


def _judge_relationship(result: Assessment, node: "Node", before: list[dict]) -> None:
    senders = {flow.from_account for flow in node.received.values()}
    if node.is_connected:
        earlier = sum(1 for t in before if t.get("other") in senders)
    else:
        refs = set(node.received)
        earlier = 1 if any(t.get("dealt_before") for t in node.transfers if t["ref"] in refs) else 0
    if earlier >= 2:
        result.add("KNOWN_SENDER", -40, f"The sender and this account dealt with each other {earlier} times before")
    elif earlier == 1:
        result.add("KNOWN_SENDER", -20, "The sender and this account dealt with each other before")
    else:
        result.add("NEW_SENDER", 12, "The sender had never dealt with this account before")


def _judge_speed(result: Assessment, node: "Node", handles_strangers: bool) -> None:
    if not node.stolen_in:
        return
    arrivals = [parse(flow.at) for flow in node.received.values()]
    # When victims share a suspect, what left for one of them says as much about the account as what left for another
    quick = [f for f in [*node.sent, *node.others_left] if any(timedelta() <= parse(f.at) - a <= QUICK for a in arrivals)]
    share = sum(flow.amount for flow in quick) / (node.stolen_in + sum(flow.amount for flow in node.others_left))
    if share >= 0.7:
        result.add("LEFT_QUICKLY", 12 if handles_strangers else 28, f"{share:.0%} of the money left within an hour of arriving")
    elif share >= 0.3:
        result.add("LEFT_QUICKLY", 6 if handles_strangers else 14, f"{share:.0%} of the money left within an hour of arriving")
    if 0.85 <= share < 1 and not handles_strangers:
        result.add("KEPT_A_CUT", 6, f"A small cut of {1 - share:.0%} stayed behind, as with a hired account")
    if node.cashed_out and not handles_strangers:
        result.add("CASHED_OUT", 8, f"{node.cashed_out:,} Tk of it was taken out as cash")


def _judge_new_senders(
    result: Assessment, node: "Node", transfers: list[dict], arrived: datetime, handles_strangers: bool
) -> None:
    worth_counting = max(500, 0.1 * max(flow.amount for flow in node.received.values()))  # not a friend's small change
    window = [t for t in transfers if t["dir"] == "IN" and t["amount"] >= worth_counting and abs(parse(t["at"]) - arrived) <= timedelta(hours=6)]
    if node.is_connected:
        start = arrived - timedelta(hours=6)
        known = {t.get("other") for t in transfers if parse(t["at"]) < start}
        strangers = len({t.get("other") for t in window if t.get("other") not in known | {"CASH"}})
    else:
        strangers = sum(1 for t in window if t.get("dealt_before") is False and t["other_bank"] != "CASH")
    if strangers < 2:
        return
    if handles_strangers:
        result.add("MANY_STRANGERS", 0, f"{strangers} new senders tonight, which is normal for a shop or an agent")
    else:
        result.add("MANY_STRANGERS", 20 if strangers >= 3 else 10, f"{strangers} people who had never paid this account paid it tonight")


def _judge_amounts(
    result: Assessment, node: "Node", transfers: list[dict], context: Context, account_type: str
) -> None:
    past = [m["in"] for m in node.record.get("monthly", []) if m["month"] < context.now.strftime("%Y-%m")]
    usual = median(past) if past else 0
    today = sum(
        t["amount"] for t in transfers
        if t["dir"] == "IN" and context.now - parse(t["at"]) <= timedelta(hours=24)
    )
    if account_type == "BUSINESS":
        if usual and today <= usual:
            result.add("USUAL_INCOME", -25, f"Today's income is within this shop's usual month of {usual:,.0f} Tk")
        elif usual:
            result.add("UNUSUAL_INCOME", 15, f"Today's income of {today:,} Tk is more than this business's usual whole month")
        return
    if context.ordinary is None:
        return
    month_limit, payment_limit = context.ordinary
    if today > max(month_limit, 1.5 * usual):
        if _is_semester_fee(node, account_type):
            result.add("SEMESTER_FEE", -10, "The money went on to a university, which fits the semester fee season")
        else:
            result.add("UNUSUAL_INCOME", 14, f"{today:,} Tk came in today, more than a usual whole month for this account")
    largest = max((flow.amount for flow in node.received.values()), default=0)
    if largest > payment_limit:
        result.add("LARGE_PAYMENT", 8, f"A payment of {largest:,} Tk is unusually large for a {account_type.lower()} account")


def _is_semester_fee(node: "Node", account_type: str) -> bool:
    if account_type != "STUDENT":
        return False
    memos = " ".join(t.get("memo") or "" for t in node.transfers if t["dir"] == "OUT").lower()
    return any(word in memos for word in UNIVERSITY_WORDS)


def _judge_history(result: Assessment, node: "Node", before: list[dict], account_type: str) -> None:
    active_months = sum(1 for m in node.record.get("monthly", []) if m["count"] >= 3)
    if account_type == "BUSINESS" and active_months >= 5:
        result.add("STEADY_BUSINESS", -25, f"A business with steady activity in {active_months} recorded months")
    if account_type == "AGENT":
        money_in = sum(t["amount"] for t in before if t["dir"] == "IN")
        money_out = sum(t["amount"] for t in before if t["dir"] == "OUT")
        if money_in and money_out and 0.4 <= money_out / money_in <= 2.5:
            result.add("REAL_AGENT", -25, "Money flows both ways, as it does for a real agent")
    sent = sum(flow.amount for flow in node.sent)
    if node.is_connected and sent >= 0.3 * node.stolen_in:  # a little shopping says nothing about the rest
        known = {t.get("other") for t in before} - {None, "CASH"}
        to_known = sum(flow.amount for flow in node.sent if flow.to_account in known)
        if to_known >= 0.6 * sent:
            result.add("KNOWN_RECEIVERS", -15, "Most of what left went to accounts this customer already dealt with")


def _judge_identity(result: Assessment, record: dict, context: Context) -> None:
    """Weak signals. They count only when the account's behaviour is already suspicious."""
    if sum(signal.points for signal in result.signals) < 30:
        return
    changed = record.get("sim_changed")
    if changed and _age(changed, context.now) <= RECENT_SIM_CHANGE:
        result.add("SIM_CHANGED", 8, "The phone's SIM was changed in the last 7 days")
    if record.get("phone") in context.phones_in_trace:
        result.add("SHARED_PHONE", 6, "Its phone number is also on another account that the money passed through")


def _age(value: str, now: datetime) -> timedelta:
    moment = parse(value)
    return now - (moment if moment.tzinfo else moment.replace(tzinfo=now.tzinfo))
