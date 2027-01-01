"""One door to the LLM. Every call is timed, priced and recorded.

The model only reads and writes text. It has no way to act, so an instruction
hidden in a message, a file or a payment note can't move any money.
"""

from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass

import anthropic

from ..storage.db import Database
from ..storage.models import LlmCall

log = logging.getLogger(__name__)

# US dollars for a million input and output tokens.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.0, 10.0)}
TIMEOUT_SECONDS = 25


@dataclass(frozen=True)
class Subject:
    """What a call was for, so that its cost lands on the right case."""

    run_id: int | None = None
    message_id: int | None = None
    case_id: int | None = None


class LlmUnavailable(Exception):
    pass


class Llm:
    def __init__(self, api_key: str, model: str, database: Database):
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=1) if api_key else None
        self._model, self._database = model, database

    async def fill_form(
        self, purpose: str, subject: Subject, system: str, text: str, form: dict, pdfs: list[bytes] | None = None
    ) -> dict:
        """Ask the model to fill in a JSON form, so that code can use the answer."""
        if self._client is None:
            raise LlmUnavailable("No ANTHROPIC_API_KEY is set")
        content: list[dict] = [_document(pdf) for pdf in pdfs or []]
        content.append({"type": "text", "text": text})
        started = time.monotonic()
        try:
            response = await self._client.messages.create(
                model=self._model, max_tokens=2000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": content}],
                tools=[{"name": "fill_form", "description": "Give the result", "input_schema": form}],
                tool_choice={"type": "tool", "name": "fill_form"},
            )
            answer = next(block.input for block in response.content if block.type == "tool_use")
        except (anthropic.APIError, StopIteration) as error:
            await self._record(purpose, subject, started, None)
            log.warning("LLM call for %s failed: %s", purpose, type(error).__name__)
            raise LlmUnavailable(str(error)) from error
        await self._record(purpose, subject, started, response.usage)
        return answer

    async def _record(self, purpose: str, subject: Subject, started: float, usage) -> None:
        call = LlmCall(
            run_id=subject.run_id, message_id=subject.message_id, case_id=subject.case_id,
            purpose=purpose, model=self._model, ok=usage is not None,
            milliseconds=int((time.monotonic() - started) * 1000),
        )
        if usage is not None:
            price_in, price_out = PRICES.get(self._model, PRICES["claude-sonnet-5-6"])
            written, read = usage.cache_creation_input_tokens or 0, usage.cache_read_input_tokens or 0
            call.input_tokens = usage.input_tokens + written + read
            call.output_tokens = usage.output_tokens
            weighted = usage.input_tokens + 1.25 * written + 0.1 * read
            call.cost_usd = (weighted * price_in + usage.output_tokens * price_out) / 1_000_000
        async with self._database.session() as session:
            session.add(call)
            await session.commit()


def _document(pdf: bytes) -> dict:
    data = base64.standard_b64encode(pdf).decode()
    return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": data}}
