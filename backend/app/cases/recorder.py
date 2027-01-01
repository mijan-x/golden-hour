"""Writes the story of a case: every step, its reason and what we were unsure about."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..city import clock
from ..privacy import hide_phones
from ..storage.models import Run, Step


def clean(value: Any) -> Any:
    if isinstance(value, str):
        return hide_phones(value)
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    return value


def record(
    session: AsyncSession, run: Run, kind: str, title: str, *,
    case_id: int | None = None, message_id: int | None = None, **detail: Any,
) -> None:
    city_time = clock.now(run).isoformat(timespec="seconds") if run.clock_city else None
    session.add(Step(
        run_id=run.id, case_id=case_id, message_id=message_id, city_time=city_time,
        kind=kind, title=hide_phones(title), detail=clean({k: v for k, v in detail.items() if v not in (None, [], {})}),
    ))
