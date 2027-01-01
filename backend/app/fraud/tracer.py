"""Follows stolen money from account to account.

When money arrives and then leaves, we count the stolen part as leaving first.
That finds every account it may have reached. Whether an account deserves a
freeze is a separate question, answered for each account by assessment.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..city.client import CityClient, CityError
from ..city.clock import parse
from .assessment import Assessment

MAX_ACCOUNTS = 14
MAX_DEPTH = 5
CASH = "CASH"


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
    def __init__(self, city: CityClient, assess: Assess):
        self._city, self._assess = city, assess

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
            if node.assessment.is_innocent or node.depth >= MAX_DEPTH:
                continue
            for flow in node.sent:
                if flow.to_account != CASH and flow.to_account not in result.victim_accounts:
                    self._receive(result, queue, flow, node.depth + 1)
        return result

    @staticmethod
    def _receive(result: Trace, queue: list[str], flow: Flow, depth: int) -> None:
        if flow.to_account == CASH:
            return
        node = result.nodes.get(flow.to_account)
        if node is None:
            if len(result.nodes) >= MAX_ACCOUNTS:
                return
            node = result.nodes[flow.to_account] = Node(flow.to_account, flow.to_bank, depth)
        known = node.received.get(flow.ref)
        if known is None or known.amount != flow.amount:
            node.received[flow.ref] = flow
            if node.account not in queue:
                queue.append(node.account)

    async def stolen_outflows(self, node: Node) -> list[Flow]:
        """Walk the account's transfers in time order, taking the stolen money out first."""
        arrivals = {flow.ref: flow.amount for flow in node.received.values()}
        first = min(parse(flow.at) for flow in node.received.values())
        flows, pool = [], 0
        for transfer in sorted(node.transfers, key=lambda t: (parse(t["at"]), t["dir"] == "OUT")):
            if parse(transfer["at"]) < first:
                continue
            if transfer["dir"] == "IN":
                pool += arrivals.get(transfer["ref"], 0)
            elif pool > 0:
                taken = min(pool, transfer["amount"])
                pool -= taken
                to_account, to_bank = await self._destination(transfer)
                flows.append(Flow(transfer["ref"], transfer["at"], taken, node.account, to_account, to_bank))
        return flows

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
