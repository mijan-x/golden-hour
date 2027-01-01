"""Everything we must remember. The city stores none of this for us."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), str: Text}


class Run(Base):
    """One play of a problem. `city_run_id` repeats across servers, `id` never does."""

    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    city_url: Mapped[str]
    city_run_id: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(12), default="JOINING")
    banks: Mapped[dict] = mapped_column(MutableDict.as_mutable(JSON), default=dict)
    policy_changes: Mapped[list] = mapped_column(MutableList.as_mutable(JSON), default=list)
    seconds_per_minute: Mapped[float] = mapped_column(Float, default=9)
    clock_city: Mapped[str | None]
    clock_real: Mapped[float | None] = mapped_column(Float)
    ends_at: Mapped[str | None]
    last_seen: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("run_id", "n"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    n: Mapped[int]
    kind: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(default=utc_now)
    processed_at: Mapped[datetime | None]
    error: Mapped[str | None]


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("run_id", "city_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    city_id: Mapped[str] = mapped_column(String(40))
    at: Mapped[str]
    bank: Mapped[str] = mapped_column(String(8))
    customer: Mapped[dict] = mapped_column(JSON)
    text: Mapped[str]
    transfer_ref: Mapped[str | None]
    attachments: Mapped[list] = mapped_column(JSON, default=list)
    reading: Mapped[dict | None] = mapped_column(JSON)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.id"), index=True)
    reply: Mapped[str | None]


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    city_id: Mapped[str | None] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # THEFT or RELEASE
    status: Mapped[str] = mapped_column(String(16), default="INVESTIGATING")
    outcome: Mapped[str | None] = mapped_column(String(20))
    facts: Mapped[dict] = mapped_column(MutableDict.as_mutable(JSON), default=dict)
    banks: Mapped[list] = mapped_column(MutableList.as_mutable(JSON), default=list)
    opened_at: Mapped[str]
    closed_at: Mapped[str | None]
    message_to_caller: Mapped[str | None]
    report_to_bank: Mapped[str | None]


class Action(Base):
    """An action, saved before it is sent so that a crash can't repeat it."""

    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("case_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    key: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(24))
    body: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="PLANNED")  # PLANNED SENT UNKNOWN DONE FAILED
    city_id: Mapped[str | None] = mapped_column(String(40), index=True)
    ready_at: Mapped[str | None]
    result: Mapped[dict | None] = mapped_column(JSON)
    attempts: Mapped[int] = mapped_column(default=0)
    started_at: Mapped[str]


class Freeze(Base):
    __tablename__ = "freezes"
    __table_args__ = (UniqueConstraint("run_id", "city_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    city_id: Mapped[str] = mapped_column(String(40))
    account_id: Mapped[str] = mapped_column(String(40), index=True)
    bank: Mapped[str] = mapped_column(String(8))
    amount: Mapped[int]
    kind: Mapped[str] = mapped_column(String(12))
    basis: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    started_at: Mapped[str | None]
    expires_at: Mapped[str | None]


class Step(Base):
    """One line of a case's story, written for a bank officer."""

    __tablename__ = "steps"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.id"), index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"), index=True)
    city_time: Mapped[str | None]
    real_time: Mapped[datetime] = mapped_column(default=utc_now)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str]
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class EngineLease(Base):
    """Held by the one engine that may work. A second engine waits until it is free."""

    __tablename__ = "engine_lease"
    id: Mapped[int] = mapped_column(primary_key=True)
    holder: Mapped[str] = mapped_column(String(40), default="")
    until: Mapped[float] = mapped_column(Float, default=0)


class LlmCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id"), index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"), index=True)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(60))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    milliseconds: Mapped[int] = mapped_column(default=0)
    ok: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class CaseLink(Base):
    """Two victims whose money went to the same suspect account."""

    __tablename__ = "case_links"
    __table_args__ = (UniqueConstraint("case_id", "other_id", "account_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    other_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(40))


class Bank(Base):
    """A bank's access to the portal. The AI works for every bank, whatever this says."""

    __tablename__ = "banks"
    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str]
    status: Mapped[str] = mapped_column(String(12), default="NOT_JOINED")  # NOT_JOINED PENDING APPROVED SUSPENDED


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(String(10))  # ADMIN or OFFICER
    bank: Mapped[str | None] = mapped_column(ForeignKey("banks.id"))
    approved: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Login(Base):
    """A signed-in browser. Only a hash of its token is kept."""

    __tablename__ = "logins"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[float] = mapped_column(Float)


class Notice(Base):
    """A short message a bank writes itself. It helps answer questions and can never allow a freeze."""

    __tablename__ = "notices"
    id: Mapped[int] = mapped_column(primary_key=True)
    bank: Mapped[str] = mapped_column(ForeignKey("banks.id"), index=True)
    text: Mapped[str]
    written_by: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)


class Correction(Base):
    """An officer's word that our view of an account was wrong, kept for later cases."""

    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    bank: Mapped[str] = mapped_column(ForeignKey("banks.id"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(40))
    account_type: Mapped[str] = mapped_column(String(20), default="")
    signals: Mapped[list] = mapped_column(JSON, default=list)
    should_be: Mapped[str] = mapped_column(String(10))  # INNOCENT or INVOLVED
    reason: Mapped[str]
    written_by: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
