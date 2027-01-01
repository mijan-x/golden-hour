"""One door to the LLM, on Cerebras. Every call is timed, priced and recorded.

The model only reads and writes text. It has no way to act, so an instruction
hidden in a message, a file or a payment note can't move any money.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass

import httpx

from ..privacy import hide_phones
from ..storage.db import Database
from ..storage.models import LlmCall
from .pages import read_pdfs

log = logging.getLogger(__name__)

URL = "https://api.cerebras.ai/v1"
PRICES = {"qwen-3.8-27b": (0.99, 1.49)}  # US dollars for a million input and output tokens
TIMEOUT_SECONDS = 20
ATTEMPTS = 3
TRY_AGAIN = {408, 409, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Subject:
    """What a call was for, so that its cost lands on the right case."""

    run_id: int | None = None
    message_id: int | None = None
    case_id: int | None = None


class LlmUnavailable(Exception):
    pass


class Llm:
    def __init__(self, api_key: str, model: str, database: Database, transport: httpx.AsyncBaseTransport | None = None):
        self._has_key, self._model, self._database = bool(api_key), model, database
        self._http = httpx.AsyncClient(
            base_url=URL, headers={"Authorization": f"Bearer {api_key}"}, timeout=TIMEOUT_SECONDS, transport=transport
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def fill_form(
        self, purpose: str, subject: Subject, system: str, text: str, form: dict, pdfs: list[bytes] | None = None
    ) -> dict:
        """Ask the model to fill in a JSON form, so that code can use the answer."""
        if not self._has_key:
            raise LlmUnavailable("No CEREBRAS_API_KEY is set")
        file_text, images = await asyncio.to_thread(read_pdfs, pdfs or [])
        content = [{"type": "image_url", "image_url": {"url": url}} for url in images]
        content.append({"type": "text", "text": hide_phones(f"{file_text}\n\n{text}".strip())})
        body = {
            "model": self._model, "max_completion_tokens": 2500, "temperature": 0, "reasoning_effort": "none",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "form", "strict": True, "schema": strict(form)}},
        }
        started = time.monotonic()
        try:
            answer = await self._send(body)
            filled = json.loads(answer["choices"][0]["message"]["content"])
            _check(filled, form)
        except (httpx.HTTPError, LlmUnavailable, KeyError, IndexError, TypeError, ValueError) as error:
            await self._record(purpose, subject, started, None)
            log.warning("LLM call for %s failed: %s", purpose, error)
            raise LlmUnavailable(str(error)) from error
        await self._record(purpose, subject, started, answer.get("usage") or {})
        return filled

    async def _send(self, body: dict) -> dict:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                response = await self._http.post("/chat/completions", json=body)
            except httpx.TransportError:
                if attempt == ATTEMPTS:
                    raise
                await asyncio.sleep(0.5 * attempt)
                continue
            if response.is_success:
                return response.json()
            if response.status_code not in TRY_AGAIN or attempt == ATTEMPTS:
                raise LlmUnavailable(f"{response.status_code} {response.text[:300]}")
            wait = response.headers.get("retry-after", "")
            await asyncio.sleep(min(float(wait), 5) if wait.replace(".", "", 1).isdigit() else attempt)
        raise AssertionError("unreachable")

    async def _record(self, purpose: str, subject: Subject, started: float, usage: dict | None) -> None:
        call = LlmCall(
            run_id=subject.run_id, message_id=subject.message_id, case_id=subject.case_id,
            purpose=purpose, model=self._model, ok=usage is not None, milliseconds=int((time.monotonic() - started) * 1000),
        )
        if usage:
            price_in, price_out = PRICES.get(self._model, PRICES["qwen-3.8-27b"])
            call.input_tokens, call.output_tokens = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
            call.cost_usd = (call.input_tokens * price_in + call.output_tokens * price_out) / 1_000_000
        async with self._database.session() as session:
            session.add(call)
            await session.commit()


def strict(form: dict) -> dict:
    """Write a form the way strict mode wants it: no type lists, and no unknown fields."""
    form = dict(form)
    kinds = form.get("type")
    if isinstance(kinds, list):
        rest = {k: v for k, v in form.items() if k not in {"type", "description"}}
        options = [{"type": "null"} if kind == "null" else strict({**rest, "type": kind}) for kind in kinds]
        return {"anyOf": options} | ({"description": form["description"]} if "description" in form else {})
    if kinds == "object":
        form["properties"] = {name: strict(value) for name, value in form["properties"].items()}
        form["additionalProperties"] = False
        form["required"] = list(form["properties"])
    if kinds == "array":
        form["items"] = strict(form["items"])
    return form


def _check(filled: dict, form: dict) -> None:
    """Code relies on these fields, so an incomplete answer counts as no answer."""
    for name in form["required"]:
        if name not in filled:
            raise ValueError(f"The answer has no '{name}'")
        allowed = form["properties"][name].get("enum")
        if allowed and filled[name] not in allowed:
            raise ValueError(f"'{filled[name]}' is not allowed for '{name}'")
