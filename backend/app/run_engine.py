"""Starts the engine: inside the web app on a laptop, or alone as a Vercel daemon.

    python -m app.run_engine
"""

from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from .ai.answers import Answerer
from .ai.library import Library
from .ai.llm import Llm
from .ai.reader import Reader
from .cases.work import Services
from .config import Settings, settings
from .engine import Engine
from .privacy import HidePhones
from .storage.db import Database

log = logging.getLogger(__name__)


def set_up_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(HidePhones())
    logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def running_engine(config: Settings, database: Database) -> AsyncIterator[None]:
    city = httpx.AsyncClient(base_url=config.city_url, headers={"Authorization": f"Bearer {config.city_key}"}, timeout=15)
    llm, library = Llm(config.cerebras_key, config.model, database), Library()
    engine = Engine(Services(database, city, llm, library, Reader(llm, library), Answerer(llm, library)), config.city_url)
    async with city:
        await engine.start()
        try:
            yield
        finally:
            await engine.stop()
            await llm.close()


async def main() -> None:
    set_up_logging()
    config = settings()
    if not config.city_key:
        raise RuntimeError("Set CITY_KEY")
    stopping = asyncio.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(name, stopping.set)
    database = Database(config.database_url)
    await database.create_tables()
    async with running_engine(config, database):
        log.info("The engine is running against %s", config.city_url)
        await stopping.wait()
        log.info("Stopping. Another engine will continue from the saved records")
    await database.close()


if __name__ == "__main__":
    asyncio.run(main())
