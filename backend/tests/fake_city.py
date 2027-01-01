"""A small Byte City for tests. It follows the documented API, with a fast clock."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timedelta

import httpx

START = datetime.fromisoformat("2027-01-01T22:50:00+06:00")
MINUTES = {"WATCH_ACCOUNT": 1, "ASK_CALLER": 5, "REQUEST_FREEZE": 6, "CONFIRM_FREEZE": 3, "RELEASE_FREEZE": 2, "ESCALATE": 8, "SEND_CODE": 1, "LIST_REQUESTS": 1}
BANKS = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY", "CA": "CASH"}


class FakeCity:
    def __init__(self, seconds_per_minute: float = 0.25, length: int = 65):
        self.spm, self.length = seconds_per_minute, length
        self.accounts, self.transfers, self.answers = {}, [], {}
        self.events, self.cases, self.actions, self.freezes, self.replies = [], {}, {}, {}, {}
        self.faults: list[str] = []
        self.receive = None
        self.began = None
        self.tasks: list[asyncio.Task] = []

    # The world

    def account(self, id: str, type: str = "PERSONAL", balance: int = 5000, owner: str = "C-1", months: int = 6, usual: int = 15000, **more):
        monthly = [{"month": f"2026-{12 - i:02d}", "in": usual, "out": usual, "count": 8} for i in range(months)]
        self.accounts[id] = {"account_id": id, "bank": BANKS[id[:2]], "view": "FULL", "type": type, "opened": "2022-01-01", "monthly": monthly,
                             "customer_id": owner, "owner": "Someone", "phone": f"01XXX-{len(self.accounts):06d}", "sim_changed": None, "balance": balance, "freezes": []} | more

    def pay(self, ref: str, minute: float, source: str, target: str, amount: int):
        """A payment `minute` city minutes after the start. Negative means before it."""
        self.transfers.append({"ref": ref, "at": START + timedelta(minutes=minute), "amount": amount, "memo": "", "from": source, "to": target})

    def now(self) -> datetime:
        return START if self.began is None else START + timedelta(minutes=(time.time() - self.began) / self.spm)

    def happened(self):
        return [t for t in self.transfers if t["at"] <= self.now() and not t.get("blocked")]

    def balance(self, account: str) -> int:
        later = sum((t["amount"] if t["to"] == account else -t["amount"]) for t in self.happened() if t["at"] > START and account in (t["to"], t["from"]))
        return self.accounts[account]["balance"] + later

    # Events

    async def send(self, kind: str, **fields):
        event = {"run_id": "R-1", "n": len(self.events) + 1, "kind": kind, "at": self.now().isoformat(timespec="seconds"), **fields}
        self.events.append(event)
        if self.receive:
            await self.receive(event)

    def later(self, minutes: float, work):
        async def run():
            await asyncio.sleep(minutes * self.spm)
            await work()
        self.tasks.append(asyncio.create_task(run()))

    async def start(self, *banks: str, token: str = "token"):
        for bank in banks:
            await self.send("BANK_JOINED", bank=bank, name=bank, token=f"{token}-{bank}")
        while self.connected != set(banks):
            await asyncio.sleep(0.02)
        self.began = time.time()
        await self.send("RUN_STARTED", starts_at=START.isoformat(), ends_at=(START + timedelta(minutes=self.length)).isoformat(), seconds_per_minute=self.spm)

    connected: set = set()

    async def write(self, id: str, text: str, accounts: list[str], ref: str | None = None, customer: str = "C-1"):
        await self.send("MESSAGE", id=id, bank=BANKS[accounts[0][:2]], customer={"id": customer, "name": "Someone", "accounts": accounts}, text=text, transfer_ref=ref, attachments=[])

    # The API

    async def handle(self, request: httpx.Request) -> httpx.Response:
        parts = request.url.path.removeprefix("/v1/runs/R-1").strip("/").split("/")
        body = json.loads(request.content) if request.content else {}
        match (request.method, *parts):
            case ("GET", ""):
                return ok({"run_id": "R-1", "status": "RUNNING", "at": self.now().isoformat(), "ends_at": "", "messages": [], "cases": list(self.cases.values())})
            case ("GET", "inbox"):
                return ok({"events": [e for e in self.events if e["n"] > int(request.url.params["after"])]})
            case ("POST", "banks", bank, "connect"):
                self.connected = self.connected | {bank}
                return ok({})
            case ("GET", "transfers", ref):
                t = next((t for t in self.happened() if t["ref"] == ref), None)
                return ok(self.full(t)) if t else fail(404, "TRANSFER_NOT_FOUND")
            case ("GET", "accounts", id):
                mine = [f for f in self.freezes.values() if f["account_id"] == id]
                return ok(self.accounts[id] | {"balance": self.balance(id), "freezes": mine})
            case ("GET", "accounts", id, "transfers"):
                found = [self.side(t, id) for t in self.happened() if id in (t["from"], t["to"])]
                return ok({"account_id": id, "transfers": sorted(found, key=lambda t: t["at"], reverse=True)})
            case ("POST", "messages", id, "reply"):
                self.replies[id] = body["message"]
                return ok({"message_id": id})
            case ("POST", "cases"):
                id = f"K-{len(self.cases) + 1}"
                self.cases[id] = {"case_id": id, "message_ids": body["message_ids"], "action_ids": [], "outcome": None}
                return ok({"case_id": id}, 201)
            case ("POST", "cases", case, "messages"):
                self.cases[case]["message_ids"].append(body["message_id"])
                return ok({"case_id": case})
            case ("POST", "cases", case, "close"):
                self.cases[case] |= body
                return ok({"case_id": case, "outcome": body["outcome"]})
            case ("POST", "cases", case, "actions"):
                return self.act(case, body)
            case ("GET", "files", _):
                return httpx.Response(200, content=b"%PDF-1.4")
            case ("GET", "actions", id):
                return ok(self.actions[id])
        return fail(404, "PATH_NOT_FOUND")

    def act(self, case: str, body: dict) -> httpx.Response:
        fault = self.faults.pop(0) if self.faults and body["type"] == "REQUEST_FREEZE" else None
        if fault == "DOWN":
            return fail(503, "BANK_UNAVAILABLE")
        id, minutes = f"A-{len(self.actions) + 1}", MINUTES[body["type"]]
        ready = self.now() + timedelta(minutes=minutes)
        action = {"action_id": id, "case_id": case, "type": body["type"], "started_at": self.now().isoformat(), "ready_at": ready.isoformat(), "result": None, "body": body}
        self.actions[id] = action
        self.cases[case]["action_ids"].append(id)

        async def finish():
            action["result"] = self.result(case, body)
            await self.send("ACTION_RESULT", action_id=id, result=action["result"])

        self.later(minutes, finish)
        if fault == "SILENT":  # the real city doesn't list this action either
            self.cases[case]["action_ids"].remove(id)
        return fail(504, "BANK_TIMEOUT") if fault == "SILENT" else ok({"action_id": id, "ready_at": ready.isoformat()}, 202)

    def result(self, case: str, body: dict) -> dict:
        match body["type"]:
            case "WATCH_ACCOUNT":
                return {"account_id": body["account_id"], "ends_at": (self.now() + timedelta(minutes=body["minutes"])).isoformat()}
            case "ASK_CALLER":
                answer = self.answers.get((body.get("message_id"), body["info"]))
                if answer is None or answer == "LATER":
                    return {"status": answer or "NONE"}
                files = [{"id": f"F-{len(self.actions)}", "name": "a.pdf", "content_type": "application/pdf", "url": "/v1/runs/R-1/files/F-1"}] if body["info"] == "POLICE_REPORT" else []
                return {"status": "AVAILABLE", "evidence_id": f"ST-{len(self.actions)}{len(self.events)}", "text": answer, "attachments": files}
            case "REQUEST_FREEZE":
                again = next((f for f in self.freezes.values() if f["account_id"] == body["account_id"] and f["kind"] == "TEMPORARY" and f["status"] == "ACTIVE"), None)
                if again:
                    self.lapse_later(again["freeze_id"])
                    return {"status": "ACCEPTED", "freeze_id": again["freeze_id"], "kind": "TEMPORARY", "renewed": True}
                account, held = body["account_id"], sum(f["amount"] for f in self.freezes.values() if f["account_id"] == body["account_id"] and f["status"] == "ACTIVE")
                if self.balance(account) - held < body["amount"]:
                    return {"status": "REJECTED", "reason": "INSUFFICIENT_BALANCE"}
                id, kind = f"FZ-{len(self.freezes) + 1}", "TEMPORARY" if body["basis"] == "NB-C14" else "PERMANENT"
                self.freezes[id] = {"freeze_id": id, "account_id": account, "amount": body["amount"], "kind": kind, "basis": body["basis"], "status": "ACTIVE"}
                for t in self.transfers:  # frozen money can't leave
                    if t["from"] == account and t["at"] > self.now():
                        t["blocked"] = True
                if kind == "TEMPORARY":
                    self.lapse_later(id)
                return {"status": "ACCEPTED", "freeze_id": id, "kind": kind}
            case "CONFIRM_FREEZE":
                self.freezes[body["freeze_id"]] |= {"kind": "PERMANENT", "basis": body["basis"]}
                return {"status": "ACCEPTED", "freeze_id": body["freeze_id"], "kind": "PERMANENT"}
            case "RELEASE_FREEZE":
                self.freezes[body["freeze_id"]]["status"] = "RELEASED"
                return {"status": "ACCEPTED", "freeze_id": body["freeze_id"]}
            case "ESCALATE":
                return {"status": "APPROVED", "evidence_id": "AP-1", "account_id": body["account_id"], "amount": body["amount"]}
            case "LIST_REQUESTS":
                mine = [a for a in self.actions.values() if a["case_id"] == case and a["type"] == "REQUEST_FREEZE"]
                return {"requests": [{"sent_at": a["started_at"], "status": "PENDING", **{k: a["body"][k] for k in ("account_id", "amount", "basis")}} | (a["result"] or {}) for a in mine]}
        raise AssertionError(body["type"])

    def lapse_later(self, id: str):
        """Like the real city, end a temporary freeze after 20 minutes, although the document says 30."""
        freeze = self.freezes[id]
        freeze["round"] = mine = freeze.get("round", 0) + 1

        async def lapse():
            if freeze["round"] == mine and freeze["kind"] == "TEMPORARY" and freeze["status"] == "ACTIVE":
                freeze["status"] = "LAPSED"
                await self.send("FREEZE_LAPSED", freeze_id=id, account_id=freeze["account_id"], amount=freeze["amount"])

        self.later(20, lapse)

    @staticmethod
    def full(t: dict) -> dict:
        return {"ref": t["ref"], "at": t["at"].isoformat(), "amount": t["amount"], "memo": t["memo"], "from_account": t["from"], "from_bank": BANKS[t["from"][:2]], "to_account": t["to"], "to_bank": BANKS[t["to"][:2]]}

    @staticmethod
    def side(t: dict, account: str) -> dict:
        out = t["from"] == account
        other = t["to"] if out else t["from"]
        return {"ref": t["ref"], "at": t["at"].isoformat(), "dir": "OUT" if out else "IN", "amount": t["amount"], "other_bank": BANKS[other[:2]], "other": other, "memo": t["memo"]}


def ok(body: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=body)


def fail(status: int, code: str) -> httpx.Response:
    return httpx.Response(status, json={"error": code, "message": code})
