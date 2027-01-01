"""The engine's lease, the Cerebras client and the PDF reader, without a network."""

from __future__ import annotations

import asyncio
import io
import json

import httpx
import pytest
from PIL import Image
from sqlalchemy import select

from app.ai.llm import Llm, LlmUnavailable, Subject, strict
from app.ai.pages import read_pdfs
from app.ai.reader import MESSAGE_FORM
from app.lease import Lease
from app.storage.db import Database
from app.storage.models import LlmCall

FORM = {"type": "object", "properties": {"intent": {"type": "string", "enum": ["THEFT"]}, "amount": {"type": ["integer", "null"]}}, "required": ["intent", "amount"]}


def scan(pages: int) -> bytes:
    images = [Image.new("RGB", (600, 800), "white") for _ in range(pages)]
    buffer = io.BytesIO()
    images[0].save(buffer, "PDF", save_all=True, append_images=images[1:])
    return buffer.getvalue()


async def ask(tmp_path, *answers: httpx.Response, pdfs=None):
    sent, waiting = [], list(answers)

    def reply(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return waiting.pop(0)

    database = Database(f"sqlite+aiosqlite:///{tmp_path}/llm.db")
    await database.create_tables()
    llm = Llm("key", "qwen-3.8-27b", database, httpx.MockTransport(reply))
    try:
        filled = await llm.fill_form("test", Subject(), "system", "text", FORM, pdfs)
    except LlmUnavailable:
        filled = None
    async with database.session() as session:
        calls = list(await session.scalars(select(LlmCall)))
    await database.close()
    return filled, sent, calls


def good(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 100}})


def test_an_answer_is_read_and_priced(tmp_path):
    filled, sent, calls = asyncio.run(ask(tmp_path, good('{"intent": "THEFT", "amount": 85000}'), pdfs=[scan(3)]))
    assert filled == {"intent": "THEFT", "amount": 85000}
    assert calls[0].cost_usd == pytest.approx(0.001139)
    images = [part for part in sent[0]["messages"][1]["content"] if part["type"] == "image_url"]
    assert 1 <= len(images) <= 2 and images[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_a_busy_service_is_tried_again(tmp_path):
    busy = httpx.Response(429, headers={"retry-after": "0"})
    filled, sent, calls = asyncio.run(ask(tmp_path, busy, good('{"intent": "THEFT", "amount": null}')))
    assert filled["amount"] is None and len(sent) == 2 and len(calls) == 1


@pytest.mark.parametrize("bad", [good("not json"), good('{"intent": "OTHER", "amount": 1}'), good('{"intent": "THEFT"}'), httpx.Response(401)])
def test_a_useless_answer_counts_as_no_answer(tmp_path, bad):
    filled, _, calls = asyncio.run(ask(tmp_path, bad))
    assert filled is None and not calls[0].ok


def test_forms_fit_strict_mode():
    def check(part: dict) -> None:
        assert not isinstance(part.get("type"), list)
        if part.get("type") == "object":
            assert part["additionalProperties"] is False and set(part["required"]) == set(part["properties"])
            for value in part["properties"].values():
                check(value)
        for option in part.get("anyOf", []):
            check(option)

    check(strict(MESSAGE_FORM))


def test_a_broken_file_does_not_stop_us():
    text, images = read_pdfs([b"not a pdf"])
    assert "could not be opened" in text and images == []


def test_only_one_engine_works_at_a_time(tmp_path):
    async def story():
        database = Database(f"sqlite+aiosqlite:///{tmp_path}/lease.db")
        await database.create_tables()
        old, new = Lease(database), Lease(database)
        assert await old.hold() and await old.hold()
        assert not await new.hold()
        await old.release()
        assert await new.hold() and not await old.hold()
        await database.close()

    asyncio.run(story())
