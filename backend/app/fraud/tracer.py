"""Follows stolen money from account to account.

When money arrives and then leaves, we count the stolen part as leaving first.
That finds every account it may have reached. Whether an account deserves a
freeze is a separate question, answered for each account by assessment.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from ..city.client import CityClient, CityError
from ..city.clock import parse
from .assessment import Assessment

MAX_ACCOUNTS = 14
MAX_DEPTH = 5
CASH = "CASH"
EVERYDAY = 0.05  # of the stolen money


@dataclass
class Flow:
    """Stolen money moving in one transfer."""

    ref: str
    at: str
    amount: int  # the stolen part, which can be less than the transfer
    from_account: str
    to_account: str
    to_bank: str


@dataclass
class Node:
    account: str
    bank: str
    depth: int
    received: dict[str, Flow] = field(default_factory=dict)
    sent: list[Flow] = field(default_factory=list)
    record: dict = field(default_factory=dict)
    transfers: list[dict] = field(default_factory=list)
    others_left: list[Flow] = field(default_factory=list)  # other victims' money that passed through
    assessment: Assessment | None = None

    @property
    def stolen_in(self) -> int:
        return sum(flow.amount for flow in self.received.values())

    @property
    def cashed_out(self) -> int:
        return sum(flow.amount for flow in self.sent if flow.to_account == CASH)

    @property
    def remaining(self) -> int:
        return self.stolen_in - sum(flow.amount for flow in self.sent)

    @property
    def is_connected(self) -> bool:
        return self.record.get("view") == "FULL"


@dataclass
class Trace:
    stolen: int
    victim_accounts: set[str]
    nodes: dict[str, Node] = field(default_factory=dict)
    not_followed: dict[str, int] = field(default_factory=dict)  # transfers past our limits, and the stolen part of each

    @property
    def cashed_out(self) -> int:
        return sum(node.cashed_out for node in self.nodes.values())

    @property
    def flows(self) -> list[Flow]:
        incoming = {ref: flow for node in self.nodes.values() for ref, flow in node.received.items()}
        cash = {flow.ref: flow for node in self.nodes.values() for flow in node.sent if flow.to_account == CASH}
        return sorted((incoming | cash).values(), key=lambda flow: flow.at)


Assess = Callable[[Node, "Trace"], Assessment]


class Tracer:
    def __init__(self, city: CityClient, assess: Assess | None, held: dict[str, int] | None = None, claimed: dict[str, int] | None = None):
        """`held` is the money we already froze in each account. It can't leave, so what leaves later is other money.

        `claimed` is how much of each transfer other cases already count as their victims' money.
        """
        self._city, self._assess, self._held, self._claimed = city, assess, held or {}, claimed or {}

    async def trace(self, stolen_transfers: list[dict], own_accounts: set[str]) -> Trace:
        result = Trace(sum(t["amount"] for t in stolen_transfers), set(own_accounts))
        queue: list[str] = []
        for transfer in stolen_transfers:
            flow = Flow(
                transfer["ref"], transfer["at"], transfer["amount"],
                transfer["from_account"], transfer["to_account"], transfer["to_bank"],
            )
            self._receive(result, queue, flow, depth=1)

        while queue:
            node = result.nodes[queue.pop(0)]
            if not node.record:
                node.record = await self._city.account(node.account)
                node.transfers = await self._city.account_transfers(node.account)
            node.sent = await self.stolen_outflows(node)
            node.assessment = self._assess(node, result)
            if node.assessment.is_innocent:
                continue
            for flow in sorted(node.sent, key=lambda f: -f.amount):  # the largest first, in case we reach a limit
                if flow.to_account == CASH or flow.to_account in result.victim_accounts:
                    continue
                if node.depth >= MAX_DEPTH:
                    result.not_followed[flow.ref] = flow.amount
                else:
                    self._receive(result, queue, flow, node.depth + 1)
        return result

    @staticmethod
    def _receive(result: Trace, queue: list[str], flow: Flow, depth: int) -> None:
        if flow.to_account == CASH:
            return
        node = result.nodes.get(flow.to_account)
        if node is None:
            if len(result.nodes) >= MAX_ACCOUNTS:
                result.not_followed[flow.ref] = flow.amount
                return
            node = result.nodes[flow.to_account] = Node(flow.to_account, flow.to_bank, depth)
        known = node.received.get(flow.ref)
        if known is None or known.amount != flow.amount:
            node.received[flow.ref] = flow
            if node.account not in queue:
                queue.append(node.account)

    async def stolen_outflows(self, node: Node) -> list[Flow]:
        """Walk the account's transfers in time order, taking the stolen money out first.

        The exception is everyday spending: a small payment to someone the customer already dealt with comes from
        their own money, if they had enough before the theft.
        """
        arrivals = {flow.ref: flow.amount for flow in node.received.values()}
        first = min(parse(flow.at) for flow in node.received.values())
        flows, pool, can_leave = [], 0, node.stolen_in - self._held.get(node.account, 0)
        own_money, familiar = self._before_the_theft(node, first)
        node.others_left = []
        for transfer in sorted(node.transfers, key=lambda t: (parse(t["at"]), t["dir"] == "OUT")):
            if parse(transfer["at"]) < first:
                continue
            if transfer["dir"] == "IN":
                pool += arrivals.get(transfer["ref"], 0)
            elif transfer["amount"] <= EVERYDAY * node.stolen_in and transfer.get("other") in familiar and transfer["amount"] <= own_money:
                own_money -= transfer["amount"]
                continue
            claimed = min(self._claimed.get(transfer["ref"], 0), transfer["amount"])
            if claimed and transfer["dir"] == "OUT":
                node.others_left.append(Flow(transfer["ref"], transfer["at"], claimed, node.account, "", ""))
            if transfer["dir"] == "OUT" and pool > 0 and can_leave > 0 and transfer["amount"] > claimed:
                taken = min(pool, can_leave, transfer["amount"] - claimed)
                pool, can_leave = pool - taken, can_leave - taken
                to_account, to_bank = await self._destination(transfer)
                flows.append(Flow(transfer["ref"], transfer["at"], taken, node.account, to_account, to_bank))
        return flows

    @staticmethod
    def _before_the_theft(node: Node, first: datetime) -> tuple[int, set[str]]:
        """The customer's own balance before the money came, and whom they had dealt with."""
        if not node.is_connected:
            return 0, set()
        since = [t for t in node.transfers if parse(t["at"]) >= first]
        change = sum(t["amount"] if t["dir"] == "IN" else -t["amount"] for t in since)
        familiar = {t["other"] for t in node.transfers if parse(t["at"]) < first and t.get("other") not in {None, CASH}}
        return max(0, node.record["balance"] - change), familiar

    async def _destination(self, transfer: dict) -> tuple[str, str]:
        if transfer["other_bank"] == CASH:
            return CASH, CASH
        if transfer.get("other"):
            return transfer["other"], transfer["other_bank"]
        try:  # an unconnected bank hides the other account in its list
            found = await self._city.transfer(transfer["ref"])
            return found["to_account"], found["to_bank"]
        except CityError:
            return "UNKNOWN", transfer["other_bank"]
