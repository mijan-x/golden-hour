"""The web application. Byte City sends every event to POST /events."""

from __future__ import annotations

import hmac
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse

from .ai.library import Library
from .config import REPOSITORY, settings
from .intake import Intake
from .portal import admin, auth, cases, notices
from .run_engine import running_engine, set_up_logging
from .storage.db import Database
from .storage.models import EngineLease

WEBSITE = REPOSITORY / "frontend" / "dist"

set_up_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = settings()
    if not config.city_key:
        raise RuntimeError("Set CITY_KEY")
    database = Database(config.database_url)
    await database.create_tables()
    async with database.session() as session:
        await auth.prepare_accounts(session, config.admin_email, config.admin_password)
    app.state.database, app.state.library = database, Library()
    app.state.intake = Intake(database, config.city_url)
    if config.run_engine:
        async with running_engine(config, database):
            yield
    else:
        yield
    await database.close()


app = FastAPI(title="Golden Hour", lifespan=lifespan)
for part in (auth, cases, admin, notices):
    app.include_router(part.router)


@app.post("/events")
async def receive_event(request: Request, authorization: str = Header("")) -> dict:
    if not hmac.compare_digest(authorization.encode(), f"Bearer {settings().city_key}".encode()):
        raise HTTPException(401, "This event is not from Byte City")
    event = await request.json()
    if event["kind"] == "CONNECTION_CHECK":
        return {"ok": True}
    return {"ok": True, "new": await request.app.state.intake.receive(event)}


@app.get("/api/health")
async def health(request: Request) -> dict:
    async with request.app.state.database.session() as session:
        lease = await session.get_one(EngineLease, 1)
    return {"ok": True, "engine_running": lease.until > time.time()}


@app.get("/{path:path}", include_in_schema=False)
async def website(path: str) -> FileResponse:
    """Serve the built front end, so that one server and one address run everything."""
    if path.startswith("api/"):
        raise HTTPException(404, "There is no such page")
    file = (WEBSITE / path).resolve()
    if not (file.is_relative_to(WEBSITE) and file.is_file()):
        file = WEBSITE / "index.html"  # the front end has its own pages
    if not file.is_file():
        raise HTTPException(404, "The front end isn't built yet")
    return FileResponse(file)
