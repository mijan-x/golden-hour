"""Plays a theft across three banks, then checks who can see and change what."""

from __future__ import annotations

import asyncio
import json

import httpx
from sqlalchemy import select

from app.ai.library import Library
from app.main import app
from app.portal.auth import prepare_accounts
from app.storage.models import Case, CaseLink

from .test_runs import Service, play, rahima, until

PASSWORD = "only-for-tests"


async def finished_run(path, second_victim: bool = False) -> Service:
    city = rahima()
    if second_victim:
        city.account("SK-8800", balance=90000, owner="C-900")
        city.pay("TX-77", -8, "SK-8800", "BC-2207", 20000)
        city.answers[("MSG-2", "HOW_IT_HAPPENED")] = "stolen"
    service = Service(city, path)
    await service.start()
    await city.start("BCB", "NEON", "DOEL")
    await city.write("MSG-1", "85 hajar taka stolen, call 01712345678", ["BC-1029"], "TX-1")
    if second_victim:
        await city.write("MSG-2", "20 hajar stolen", ["SK-8800"], "TX-77", customer="C-900")
    await until(lambda: all(city.cases.get(k, {}).get("outcome") for k in (("K-1", "K-2") if second_victim else ("K-1",))))
    app.state.database, app.state.library = service.database, Library()
    async with service.database.session() as session:
        await prepare_accounts(session, "admin@test.city", PASSWORD)
    return service


def browser() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://portal")


async def sign_in(email: str) -> httpx.AsyncClient:
    page = browser()
    assert (await page.post("/api/auth/sign-in", json={"email": email, "password": PASSWORD})).status_code == 200
    return page


async def officer_of(bank: str, admin: httpx.AsyncClient) -> httpx.AsyncClient:
    email = f"{bank.lower()}@test.city"
    form = {"email": email, "password": PASSWORD, "name": f"{bank} officer", "bank": bank}
    assert (await browser().post("/api/auth/sign-up", json=form)).status_code == 201
    assert (await admin.post(f"/api/admin/banks/{bank}/approve")).status_code == 200
    return await sign_in(email)


def test_access_follows_approval_and_suspension(tmp_path):
    async def story(path):
        service = await finished_run(path)
        admin = await sign_in("admin@test.city")
        form = {"email": "n@test.city", "password": PASSWORD, "name": "Nila", "bank": "NEON"}
        await browser().post("/api/auth/sign-up", json=form)
        nila = await sign_in("n@test.city")
        assert (await nila.get("/api/auth/me")).json()["access"] == "PENDING"
        assert (await nila.get("/api/cases")).status_code == 403
        await admin.post("/api/admin/banks/NEON/approve")
        assert len((await nila.get("/api/cases")).json()) == 1
        await admin.post("/api/admin/banks/NEON/suspend")
        assert (await nila.get("/api/cases")).status_code == 403
        assert (await nila.get("/api/admin/overview")).status_code == 403
        assert (await browser().get("/api/cases")).status_code == 401
        await service.crash()

    play(story, tmp_path)


def test_each_bank_sees_only_what_concerns_it(tmp_path):
    async def story(path):
        service = await finished_run(path)
        admin = await sign_in("admin@test.city")
        neon, bcb, ohb = [await officer_of(b, admin) for b in ("NEON", "BCB", "OHB")]
        for page in (neon, bcb):
            assert (await page.get("/api/cases/1")).status_code == 200
        assert (await ohb.get("/api/cases")).json() == [] and (await ohb.get("/api/cases/1")).status_code == 404

        seen = json.dumps((await neon.get("/api/cases/1")).json(), ensure_ascii=False)
        assert "NB-4471" in seen
        for private in ("BC-1029", "BC-2207", "DW-0090", "hajar", "01712345678"):
            assert private not in seen
        assert "hajar" in json.dumps((await bcb.get("/api/cases/1")).json()) and "DW-0090" not in (await bcb.get("/api/cases/1")).text
        everything = (await admin.get("/api/cases/1")).text
        assert "DW-0090" in everything and "01712345678" not in everything
        await service.crash()

    play(story, tmp_path)


def test_victims_of_one_criminal_are_linked(tmp_path):
    async def story(path):
        service = await finished_run(path, second_victim=True)
        async with service.database.session() as session:
            links = list(await session.scalars(select(CaseLink)))
            assert "BC-2207" in {link.account_id for link in links}
        admin = await sign_in("admin@test.city")
        assert (await admin.get("/api/cases/1")).json()["linked"]
        await service.crash()

    play(story, tmp_path)


def test_a_correction_changes_a_later_case(tmp_path):
    async def story(path):
        service = await finished_run(path)
        admin = await sign_in("admin@test.city")
        neon = await officer_of("NEON", admin)
        wrong = {"account": "BC-2207", "should_be": "INNOCENT", "reason": "Known to the branch"}
        assert (await neon.post("/api/cases/1/corrections", json=wrong)).status_code == 403
        right = wrong | {"account": "NB-4471"}
        assert (await neon.post("/api/cases/1/corrections", json=right)).status_code == 201

        await service.crash()
        city = rahima()
        later = Service(city, path)  # the same database, and a new container that starts from R-1 again
        await later.start()
        await city.start("BCB", "NEON", "DOEL", token="new")
        await city.write("MSG-1", "85 hajar stolen", ["BC-1029"], "TX-1")
        await until(lambda: city.cases.get("K-1", {}).get("outcome"))
        assert "NB-4471" not in {f["account_id"] for f in city.freezes.values()}
        async with later.database.session() as session:
            runs = {c.run_id for c in await session.scalars(select(Case))}
        assert len(runs) == 2, "The second R-1 must be a new run"
        assert any("correction 1" in s["reason"] for step in await later.steps("ASSESSMENT") for s in step.detail.get("for_account", []))
        await later.crash()

    play(story, tmp_path)


def test_notices_belong_to_one_bank(tmp_path):
    async def story(path):
        service = await finished_run(path)
        admin = await sign_in("admin@test.city")
        neon, bcb = await officer_of("NEON", admin), await officer_of("BCB", admin)
        made = (await neon.post("/api/notices", json={"text": "On Thursday our branches close at 2 PM."})).json()
        assert (await bcb.get("/api/notices")).json() == []
        assert (await bcb.delete(f"/api/notices/{made['id']}")).status_code == 404
        changed = await neon.put(f"/api/notices/{made['id']}", json={"text": "We close at 3 PM."})
        assert changed.json()["text"] == "We close at 3 PM."
        assert (await neon.delete(f"/api/notices/{made['id']}")).status_code == 204
        ids = {d["id"] for d in (await neon.get("/api/documents")).json()}
        assert "NB-M03" in ids and "CN-01" in ids and "BC-M04" not in ids and "FC-02" not in ids
        overview = (await admin.get("/api/admin/overview")).json()
        assert overview["cases"] == 1 and overview["frozen"] == 85000
        assert (await admin.get("/api/admin/problems")).status_code == 200
        await service.crash()

    play(story, tmp_path)


def test_a_new_admin_password_replaces_the_old_one(tmp_path):
    async def story(path):
        service = await finished_run(path)
        admin = await sign_in("admin@test.city")
        async with service.database.session() as session:
            await prepare_accounts(session, "admin@test.city", "another-long-password")
        assert (await admin.get("/api/cases")).status_code == 401  # signed out at once
        sign = {"email": "admin@test.city", "password": PASSWORD}
        assert (await browser().post("/api/auth/sign-in", json=sign)).status_code == 401
        assert (await browser().post("/api/auth/sign-in", json=sign | {"password": "another-long-password"})).status_code == 200
        await service.crash()

    play(story, tmp_path)
