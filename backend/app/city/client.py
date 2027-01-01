"""The only place that talks to the Byte City API."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import quote

import httpx

REQUESTS_PER_SECOND = 8  # the city allows 10 for each run
READ_ATTEMPTS = 4


class CityError(Exception):
    def __init__(self, status: int, code: str, message: str, body: dict | None = None):
        super().__init__(f"{code}: {message}")
        self.status, self.code, self.body = status, code, body or {}

    @property
    def did_not_happen(self) -> bool:
        return self.code in {"BANK_UNAVAILABLE", "SLOW_DOWN"}

    @property
    def may_have_happened(self) -> bool:
        return self.code in {"BANK_TIMEOUT", "NO_ANSWER", "CITY_ERROR"}


class RateLimiter:
    """Spaces requests evenly, so that a burst can't pass the city's limit."""

    def __init__(self, per_second: float):
        self._gap = 1 / per_second
        self._next = 0.0

    async def wait(self) -> None:
        now = time.monotonic()
        start = max(now, self._next)
        self._next = start + self._gap
        await asyncio.sleep(start - now)


class CityClient:
    """Calls for one run. Every run has its own request limit."""

    def __init__(self, http: httpx.AsyncClient, run: str):
        self.one_trace_at_a_time = asyncio.Lock()  # two cases must not count the same money
        self._http, self._run, self._limiter = http, run, RateLimiter(REQUESTS_PER_SECOND)

    async def _send(self, method: str, path: str, **options: Any) -> httpx.Response:
        await self._limiter.wait()
        try:
            response = await self._http.request(method, path, **options)
        except httpx.ConnectError as error:
            raise CityError(0, "BANK_UNAVAILABLE", "The city can't be reached") from error
        except httpx.TransportError as error:
            raise CityError(0, "NO_ANSWER", "The city didn't answer") from error
        if response.is_success:
            return response
        try:
            body = response.json()
        except ValueError:
            body = {}
        raise CityError(response.status_code, body.get("error", "CITY_ERROR"), body.get("message", ""), body)

    async def _read(self, path: str, **options: Any) -> httpx.Response:
        for attempt in range(1, READ_ATTEMPTS + 1):
            try:
                return await self._send("GET", path, **options)
            except CityError as error:
                if attempt == READ_ATTEMPTS or not (error.did_not_happen or error.may_have_happened):
                    raise
                await asyncio.sleep(0.4 * attempt)
        raise AssertionError("unreachable")

    async def _post(self, path: str, body: dict, key: str | None = None) -> dict:
        headers = {"Idempotency-Key": key} if key else None
        return (await self._send("POST", f"/v1/runs/{self._run}{path}", json=body, headers=headers)).json()

    async def run(self) -> dict:
        return (await self._read(f"/v1/runs/{self._run}")).json()

    async def inbox(self, after: int) -> list[dict]:
        return (await self._read(f"/v1/runs/{self._run}/inbox", params={"after": after})).json()["events"]

    async def connect_bank(self, bank: str, token: str) -> None:
        await self._post(f"/banks/{bank}/connect", {"token": token})

    async def transfer(self, ref: str) -> dict:
        return (await self._read(f"/v1/runs/{self._run}/transfers/{quote(ref, safe='')}")).json()

    async def account(self, account: str) -> dict:
        return (await self._read(f"/v1/runs/{self._run}/accounts/{quote(account, safe='')}")).json()

    async def account_transfers(self, account: str) -> list[dict]:
        path = f"/v1/runs/{self._run}/accounts/{quote(account, safe='')}/transfers"
        return (await self._read(path)).json()["transfers"]

    async def action(self, action: str) -> dict:
        return (await self._read(f"/v1/runs/{self._run}/actions/{action}")).json()

    async def freeze(self, freeze: str) -> dict:
        return (await self._read(f"/v1/runs/{self._run}/freezes/{freeze}")).json()

    async def file(self, url: str) -> bytes:
        return (await self._read(url)).content

    async def reply(self, message: str, text: str) -> None:
        await self._post(f"/messages/{message}/reply", {"message": text})

    async def open_case(self, message: str) -> str:
        try:
            return (await self._post("/cases", {"message_ids": [message]}))["case_id"]
        except CityError as error:
            if error.code == "MESSAGE_IN_CASE":  # an earlier attempt worked
                return error.body["case_id"]
            raise

    async def add_message(self, case: str, message: str) -> None:
        try:
            await self._post(f"/cases/{case}/messages", {"message_id": message})
        except CityError as error:
            if error.code != "MESSAGE_IN_CASE":
                raise

    async def start_action(self, case: str, body: dict, key: str) -> dict:
        return await self._post(f"/cases/{case}/actions", body, key)

    async def close_case(self, case: str, body: dict) -> None:
        try:
            await self._post(f"/cases/{case}/close", body)
        except CityError as error:
            if error.code != "CASE_CLOSED":
                raise
