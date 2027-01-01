"""The web application. Byte City sends every event to POST /events."""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException, Request

from .ai.answers import Answerer
from .ai.library import Library
from .ai.llm import Llm
from .ai.reader import Reader
from .cases.work import Services
from .config import settings
from .engine import Engine
from .privacy import HidePhones
from .storage.db import Database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for handler in logging.getLogger().handlers:
    handler.addFilter(HidePhones())
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = settings()
    if not config.city_key:
        raise RuntimeError("Set CITY_KEY in .env")
    database = Database(config.database_url)
    await database.create_tables()
    headers = {"Authorization": f"Bearer {config.city_key}"}
    async with httpx.AsyncClient(base_url=config.city_url, headers=headers, timeout=15) as http:
        llm, library = Llm(config.anthropic_key, config.model, database), Library()
        services = Services(database, http, llm, library, Reader(llm, library), Answerer(llm, library))
        app.state.engine = Engine(services, config.city_url)
        await app.state.engine.start()
        yield
        await app.state.engine.stop()
    await database.close()


app = FastAPI(title="Golden Hour", lifespan=lifespan)


@app.post("/events")
async def receive_event(request: Request, authorization: str = Header("")) -> dict:
    if not hmac.compare_digest(authorization.encode(), f"Bearer {settings().city_key}".encode()):
        raise HTTPException(401, "This event is not from Byte City")
    event = await request.json()
    if event["kind"] == "CONNECTION_CHECK":
        return {"ok": True}
    return {"ok": True, "new": await request.app.state.engine.receive(event)}


@app.get("/health")
async def health() -> dict:
    return {"ok": True}
