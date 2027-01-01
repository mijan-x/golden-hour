"""City time. It runs faster than ours, and it never waits."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from ..storage.models import Run


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def set_clock(run: Run, city_time: str) -> None:
    """Keep the latest reading, because an event that arrives late shows an old time."""
    reading = parse(city_time)
    if run.clock_city is None or reading > now(run):
        run.clock_city, run.clock_real = city_time, time.time()


def now(run: Run) -> datetime:
    if run.clock_city is None or run.clock_real is None:
        raise RuntimeError("The run has no clock yet")
    if run.status == "JOINING":
        return parse(run.clock_city)
    passed = (time.time() - run.clock_real) / run.seconds_per_minute
    return parse(run.clock_city) + timedelta(minutes=passed)


def minutes_left(run: Run) -> float:
    if run.ends_at is None:
        return float("inf")
    return (parse(run.ends_at) - now(run)).total_seconds() / 60
