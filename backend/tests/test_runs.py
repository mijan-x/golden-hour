"""Plays whole runs against the fake city."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest
from sqlalchemy import select

from app.ai.answers import Answerer
from app.ai.library import Library
from app.ai.reader import Reader, read_without_llm
from app.cases.work import Services
from app.city import client
from app.engine import Engine
from app.intake import Intake
from app.storage.db import Database
from app.storage.models import Step

from .fake_city import FakeCity

client.REQUESTS_PER_SECOND = 400


class ScriptedLlm:
    """Stands in for the model: simple readings, decided by words in the text."""

    async def fill_form(self, purpose, subject, system, text, form, pdfs=None):
        story = "DECEIVED" if "tricked" in text else "DISPUTE" if "late delivery" in text else "UNAUTHORISED" if "stolen" in text else "UNCLEAR"
        if purpose == "answer question":
            return {"answer": "Open on Sunday.", "sources": ["BC-N21"], "could_answer": True}
        if purpose == "read message":
            words = text.split("<message>")[1]
            relative = {"about_someone_else": True, "owner_name": "Roheema Khatun"} if "my mother" in words else {}
            return read_without_llm(words) | {"story": story, "payment_count": 2 if "twice" in words else None} | relative
        source = "SALE" if "sold" in text else "SALARY" if "salary" in text else "NOT_SAID"
        answer = text.split("<answer>")[1]
        story = "DISPUTE" if "deadline" in answer else story
        amount = 85000 if "GD copy" in text else None
        return {"story": story, "amount": amount, "payment_count": None, "transfer_ids": [], "account_ids": [], "money_source": source, "payer_name": None, "knows_payer": None, "code": None, "summary": text[-60:]}


class Service:
    """Our backend, wired to a fake city."""

    def __init__(self, city: FakeCity, path):
        self.city, self.database = city, Database(f"sqlite+aiosqlite:///{path}/test.db")

    async def start(self):
        await self.database.create_tables()
        self.http = httpx.AsyncClient(base_url="http://city", transport=httpx.MockTransport(self.city.handle))
        llm, library = ScriptedLlm(), Library()
        self.engine = Engine(Services(self.database, self.http, llm, library, Reader(llm, library), Answerer(llm, library)), "http://city")
        await self.engine.start()
        self.city.receive = Intake(self.database, "http://city").receive

    async def crash(self):
        self.city.receive = None
        await self.engine.stop()

    async def steps(self, kind: str) -> list[Step]:
        async with self.database.session() as session:
            return list(await session.scalars(select(Step).where(Step.kind == kind)))


async def until(condition, seconds: float = 25):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end, "It took too long"
        await asyncio.sleep(0.05)


def rahima(**options) -> FakeCity:
    """85,000 Tk goes through a hired student account to a bank and a wallet."""
    city = FakeCity(**options)
    city.account("BC-1029", balance=10000)
    city.account("BC-2207", "STUDENT", balance=3983, owner="C-204", usual=6000)
    city.account("NB-4471", "PERSONAL", balance=51000, owner="C-300", usual=8000)
    city.account("DW-0090", "STUDENT", balance=36000, owner="C-301", usual=5000)
    city.pay("TX-1", -9, "BC-1029", "BC-2207", 85000)
    city.pay("TX-2", -6, "BC-2207", "NB-4471", 50000)
    city.pay("TX-3", -5, "BC-2207", "DW-0090", 35000)
    city.pay("TX-4", 30, "NB-4471", "CASH", 50000)
    city.pay("TX-5", 30, "DW-0090", "CASH", 35000)
    city.answers = {("MSG-1", "HOW_IT_HAPPENED"): "my money was stolen", ("MSG-1", "POLICE_REPORT"): "GD copy"}
    return city


def play(story, tmp_path):
    asyncio.run(asyncio.wait_for(story(tmp_path), 60))


def test_stolen_money_is_frozen_in_two_banks(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar taka stolen!!", ["BC-1029"], "TX-1")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        held = {(f["account_id"], f["amount"], f["kind"]) for f in city.freezes.values()}
        assert held == {("DW-0090", 35000, "PERMANENT"), ("NB-4471", 50000, "PERMANENT")}
        # NB-M03 if the police report is already here, and otherwise NB-C14 with a confirmation
        assert {f["basis"] for f in city.freezes.values()} <= {"DW-C11", "NB-C14", "NB-M03"}
        assert city.cases["K-1"]["outcome"] == "RECOVERED"
        decisions = await service.steps("DECISION")
        assert all(d.detail["documents"] and d.detail["evidence"] for d in decisions)
        await service.crash()

    play(story, tmp_path)


def test_a_liar_cannot_freeze_a_regular_partner(tmp_path):
    async def story(path):
        city = FakeCity()
        city.account("BC-1", balance=90000)
        city.account("NB-5", "PERSONAL", owner="C-9", balance=40000, usual=30000)
        for month in range(1, 5):
            city.pay(f"TX-{month}0", -43200 * month, "BC-1", "NB-5", 20000)
        city.pay("TX-9", -20, "BC-1", "NB-5", 20000)
        city.answers = {("MSG-1", "HOW_IT_HAPPENED"): "it was stolen"}
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON")
        await city.write("MSG-1", "stolen, freeze him now", ["BC-1"], "TX-9")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert city.cases["K-1"]["outcome"] == "REJECTED" and not city.freezes
        await service.crash()

    play(story, tmp_path)


@pytest.mark.parametrize("fault", ["SILENT", "DOWN"])
def test_a_bank_failure_never_freezes_twice(tmp_path, fault):
    async def story(path):
        city = rahima()
        city.faults = [fault]
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert sorted(f["account_id"] for f in city.freezes.values()) == ["DW-0090", "NB-4471"]
        assert city.cases["K-1"]["outcome"] == "RECOVERED"
        await service.crash()

    play(story, tmp_path)


def test_a_crash_in_the_middle_repeats_nothing(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await until(lambda: any(a["type"] == "REQUEST_FREEZE" for a in city.actions.values()))
        await service.crash()
        await asyncio.sleep(1.8)  # about seven city minutes, so results arrive while we are away
        service = Service(city, path)
        await service.start()
        await until(lambda: city.cases["K-1"].get("outcome"))
        assert sorted(f["account_id"] for f in city.freezes.values()) == ["DW-0090", "NB-4471"]
        assert len(await service.steps("RECOVERY")) >= 1
        await service.crash()

    play(story, tmp_path)


def test_events_are_kept_while_the_engine_is_stopped(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await service.engine.stop()  # the event API still answers
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await asyncio.sleep(0.8)
        assert not city.cases
        await service.start()
        await until(lambda: city.cases.get("K-1", {}).get("outcome") == "RECOVERED")
        recovery = (await service.steps("RECOVERY"))[-1]
        assert recovery.detail["missed_events"] >= 1  # the message that waited
        await service.crash()

    play(story, tmp_path)


def test_dying_while_sending_a_freeze_never_repeats_it(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        act, died = city.act, asyncio.Event()

        def act_and_die(case, body):
            answer = act(case, body)
            if body["type"] == "REQUEST_FREEZE" and not died.is_set():
                died.set()
                raise asyncio.CancelledError  # the bank has the request, and we never hear so
            return answer

        city.act = act_and_die
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await died.wait()
        await service.crash()
        await service.start()
        await until(lambda: city.cases["K-1"].get("outcome"))
        asked = [(a["body"]["account_id"]) for a in city.actions.values() if a["type"] == "REQUEST_FREEZE"]
        assert sorted(asked) == ["DW-0090", "NB-4471"]
        await service.crash()

    play(story, tmp_path)


def test_two_reports_of_one_theft_share_a_case(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await asyncio.gather(
            city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1"),
            city.write("MSG-2", "my mother's money was stolen TX-1", ["SK-7"], "TX-1", customer="C-77"),
        )
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert len(city.cases) == 1 and set(city.cases["K-1"]["message_ids"]) == {"MSG-1", "MSG-2"}
        await service.crash()

    play(story, tmp_path)


def test_an_honest_shop_gets_its_money_back(tmp_path):
    async def story(path):
        city = FakeCity()
        city.account("DW-7", "BUSINESS", owner="C-5", balance=90000, usual=200000)
        city.account("BC-8", owner="C-6")
        for day in range(1, 30):
            city.pay(f"TX-{day}", -1440 * day, "BC-8", "DW-7", 3000)
        city.pay("TX-99", -60, "BC-8", "DW-7", 12000)
        city.freezes["FZ-OLD"] = {"freeze_id": "FZ-OLD", "account_id": "DW-7", "amount": 12000, "kind": "PERMANENT", "basis": "DW-C11", "status": "ACTIVE"}
        city.answers = {("MSG-1", "SOURCE_OF_MONEY"): "I sold rice to a customer"}
        service = Service(city, path)
        await service.start()
        await city.start("DOEL", "BCB")
        await city.write("MSG-1", "my shop account is frozen, please release", ["DW-7"], customer="C-5")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert city.cases["K-1"]["outcome"] == "RELEASED" and city.freezes["FZ-OLD"]["status"] == "RELEASED"
        await service.crash()

    play(story, tmp_path)


def test_a_temporary_freeze_lives_until_the_police_report_comes(tmp_path):
    async def story(path):
        city = rahima()
        city.answers[("MSG-1", "POLICE_REPORT")] = "LATER"
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await until(lambda: any(f["kind"] == "TEMPORARY" for f in city.freezes.values()))

        async def bring_report():
            report = {"id": "F-9", "name": "gd.pdf", "content_type": "application/pdf", "url": "/v1/runs/R-1/files/F-9"}
            await city.send("CALLER_UPDATE", message_id="MSG-1", info="POLICE_REPORT", evidence_id="ST-99", text="GD copy", attachments=[report])

        city.later(28, bring_report)
        await until(lambda: city.cases["K-1"].get("outcome"))
        assert city.cases["K-1"]["outcome"] == "RECOVERED"
        await service.crash()

    play(story, tmp_path)


def test_a_relative_without_an_id_joins_the_same_case(tmp_path):
    async def story(path):
        city = rahima()
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        event = {"bank": "BCB", "customer": {"id": "C-118", "name": "Rahima Khatun", "accounts": ["BC-1029"]}, "attachments": []}
        await city.send("MESSAGE", id="MSG-1", text="85 hajar stolen", transfer_ref="TX-1", **event)
        await until(lambda: city.cases.get("K-1"))
        await city.write("MSG-2", "my mother lost 85 hajar, stolen", ["DW-0317"], customer="C-119")
        await until(lambda: city.cases["K-1"].get("outcome"))
        assert city.cases["K-1"]["message_ids"] == ["MSG-1", "MSG-2"] and len(city.cases) == 1
        await service.crash()

    play(story, tmp_path)


def test_all_payments_of_a_split_theft_are_found(tmp_path):
    async def story(path):
        city = FakeCity()
        city.account("DW-1", balance=90000)
        for number in range(3):
            city.account(f"DW-5{number}0", "STUDENT", balance=21000, owner=f"C-{number}", usual=3000)
            city.pay(f"TX-{number}", -10 + number, "DW-1", f"DW-5{number}0", 20000)
        city.answers = {("MSG-1", "HOW_IT_HAPPENED"): "stolen"}
        service = Service(city, path)
        await service.start()
        await city.start("DOEL")
        await city.write("MSG-1", "60 hajar stolen", ["DW-1"], "TX-1")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert sum(f["amount"] for f in city.freezes.values()) == 60000 and city.cases["K-1"]["outcome"] == "RECOVERED"
        await service.crash()

    play(story, tmp_path)


def test_one_odd_detail_does_not_undo_a_theft_report(tmp_path):
    async def story(path):
        city = rahima()
        city.answers[("MSG-1", "HOW_IT_HAPPENED")] = "he said pay before the deadline"
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "85 hajar stolen, I was tricked", ["BC-1029"], "TX-1")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert city.cases["K-1"]["outcome"] == "RECOVERED"
        await service.crash()

    play(story, tmp_path)


def test_a_question_gets_an_answer_and_no_case(tmp_path):
    async def story(path):
        city = FakeCity()
        city.account("BC-1")
        service = Service(city, path)
        await service.start()
        await city.start("BCB")
        await city.write("MSG-1", "When do the branches open?", ["BC-1"])
        await until(lambda: "MSG-1" in city.replies)
        assert not city.cases
        await service.crash()

    play(story, tmp_path)


def test_victims_who_share_a_suspect_never_share_the_same_taka(tmp_path):
    async def story(path):
        """Both paid 10,000. Half left, and half is still there. It belongs to the second victim."""
        city = FakeCity()
        city.account("BC-1", owner="C-1")
        city.account("BC-2", owner="C-2")
        city.account("DW-5", "STUDENT", balance=10000, owner="C-5", usual=5000)
        city.account("NB-6", "STUDENT", balance=10500, owner="C-6", usual=5000)
        city.pay("TX-1", -20, "BC-1", "DW-5", 10000)
        city.pay("TX-2", -19, "BC-2", "DW-5", 10000)
        city.pay("TX-3", -10, "DW-5", "NB-6", 10000)
        city.answers = {("MSG-1", "HOW_IT_HAPPENED"): "it was stolen", ("MSG-2", "HOW_IT_HAPPENED"): "it was stolen"}
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "10 hajar stolen", ["BC-1"], "TX-1")
        await city.write("MSG-2", "10 hajar stolen", ["BC-2"], "TX-2", customer="C-2")
        await until(lambda: all(city.cases.get(k, {}).get("outcome") for k in ("K-1", "K-2")))
        assert sorted((f["account_id"], f["amount"]) for f in city.freezes.values()) == [("DW-5", 10000), ("NB-6", 10000)]
        assert {city.cases[k]["outcome"] for k in ("K-1", "K-2")} == {"RECOVERED"}
        await service.crash()

    play(story, tmp_path)


def test_payments_that_only_add_up_are_never_frozen(tmp_path):
    async def story(path):
        city = FakeCity()
        city.account("BC-1")
        city.account("NB-7", balance=9000, owner="C-7")
        city.account("DW-8", balance=9000, owner="C-8")
        city.pay("TX-1", -90, "BC-1", "NB-7", 3000)
        city.pay("TX-2", -30, "BC-1", "DW-8", 4500)
        service = Service(city, path)
        await service.start()
        await city.start("BCB", "NEON", "DOEL")
        await city.write("MSG-1", "7,500 taka stolen", ["BC-1"])
        await until(lambda: any(a["type"] == "ASK_CALLER" for a in city.actions.values()))
        await asyncio.sleep(1)
        assert not city.freezes and not any(a["type"] == "REQUEST_FREEZE" for a in city.actions.values())
        await service.crash()

    play(story, tmp_path)
