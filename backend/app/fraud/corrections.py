"""Lets officers teach the system, within limits.

A correction counts for the same account, and a little for accounts of the same
kind at the same bank that behaved alike. It is never strong enough to freeze
an account by itself, so one mistaken or dishonest officer can't do harm.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..storage.models import Correction
from .assessment import Assessment

if TYPE_CHECKING:
    from .tracer import Node

SAME_ACCOUNT_POINTS = 30
SIMILAR_CASE_POINTS = 15
ALIKE = 0.6  # the share of signals that two accounts must have in common


async def load_corrections(session: AsyncSession) -> list[Correction]:
    return list(await session.scalars(select(Correction).order_by(Correction.id.desc())))


async def weigh_corrections(session: AsyncSession, assessment: Assessment, node: "Node") -> None:
    apply_corrections(assessment, node, await load_corrections(session))


def apply_corrections(assessment: Assessment, node: "Node", corrections: list[Correction]) -> None:
    """Use the best match only, so that repeated corrections don't add up."""
    here = [c for c in corrections if c.bank == node.bank]
    same = next((c for c in here if c.account_id == node.account), None)
    kind = node.record.get("type", "")
    similar = next((c for c in here if c.account_type == kind and _likeness(c.signals, assessment.codes) >= ALIKE), None)
    found = same or similar
    if found is None:
        return
    points = SAME_ACCOUNT_POINTS if same else SIMILAR_CASE_POINTS
    about = "this account" if same else "a similar case"
    sign = 1 if found.should_be == "INVOLVED" else -1
    assessment.add("CORRECTION", sign * points, f"An officer corrected us about {about} (correction {found.id}): {found.reason}")


def _likeness(one: list[str], two: list[str]) -> float:
    first, second = set(one) - {"CORRECTION"}, set(two) - {"CORRECTION"}
    return len(first & second) / len(first | second) if first | second else 0.0
