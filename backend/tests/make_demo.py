"""Fills the local database with one finished run, for work on the front end.

It needs no Test Runner and no AI key. Run it from the backend folder:
    python -m tests.make_demo
"""

from __future__ import annotations

import asyncio

import httpx

from app.ai.answers import Answerer
from app.ai.library import Library
from app.ai.reader import Reader
from app.cases.work import Services
from app.config import settings
from app.engine import Engine
from app.intake import Intake
from app.portal.auth import hash_password, prepare_accounts
from app.storage.db import Database
from app.storage.models import Bank, Notice, User
from sqlalchemy import select

from .test_runs import ScriptedLlm, rahima, until

PASSWORD = "demo-only-2027"


async def main() -> None:
    city = rahima(seconds_per_minute=0.5)
    city.account("SK-8800", balance=90000, owner="C-900")
    city.account("BC-7001", "BUSINESS", owner="C-700", balance=150000, usual=200000)
    city.pay("TX-77", -8, "SK-8800", "BC-2207", 20000)
    for day in range(1, 25):
        city.pay(f"TX-70{day:02d}", -1440 * day, "BC-1029", "BC-7001", 2500)
    city.pay("TX-7099", -90, "BC-1029", "BC-7001", 12000)
    city.freezes["FZ-90"] = {"freeze_id": "FZ-90", "account_id": "BC-7001", "amount": 12000, "kind": "PERMANENT", "basis": "BC-M04", "status": "ACTIVE"}
    city.answers |= {("MSG-2", "HOW_IT_HAPPENED"): "stolen", ("MSG-3", "SOURCE_OF_MONEY"): "I sold rice to a regular customer"}
    city.faults = ["SILENT"]

    database = Database(settings().database_url)
    await database.create_tables()
    async with database.session() as session:
        await prepare_accounts(session, "admin@demo.city", PASSWORD)
        for bank_id in ("BCB", "NEON"):
            (await session.get_one(Bank, bank_id)).status = "APPROVED"
            email = f"{bank_id.lower()}@demo.city"
            if not await session.scalar(select(User).where(User.email == email)):
                session.add(User(email=email, name=f"{bank_id} officer", password_hash=hash_password(PASSWORD), role="OFFICER", bank=bank_id, approved=True))
                session.add(Notice(bank=bank_id, text="On Thursday our branches close at 2 PM.", written_by=f"{bank_id} officer"))
        await session.commit()

    http = httpx.AsyncClient(base_url="http://demo", transport=httpx.MockTransport(city.handle))
    llm, library = ScriptedLlm(), Library()
    engine = Engine(Services(database, http, llm, library, Reader(llm, library), Answerer(llm, library)), "http://demo")
    await engine.start()
    city.receive = Intake(database, "http://demo").receive
    print("Playing a run. This takes about half a minute...")
    await city.start("BCB", "NEON", "DOEL")
    await city.write("MSG-1", "amar account theke 85 hajar taka stolen!!", ["BC-1029"], "TX-1")
    await city.write("MSG-2", "20 hajar stolen", ["SK-8800"], "TX-77", customer="C-900")
    await city.write("MSG-3", "my shop account is frozen, please release", ["BC-7001"], customer="C-700")
    await city.write("MSG-4", "When do the branches open?", ["BC-1029"])
    await until(lambda: len(city.cases) == 3 and all(c["outcome"] for c in city.cases.values()), 50)
    await city.send("RUN_ENDED")
    await asyncio.sleep(1)
    await engine.stop()
    await database.close()
    print(f"Ready. Sign in as admin@demo.city, bcb@demo.city or neon@demo.city with {PASSWORD}")


if __name__ == "__main__":
    asyncio.run(main())
