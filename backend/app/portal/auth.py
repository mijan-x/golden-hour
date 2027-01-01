"""Sign-up, sign-in, and who may see what."""

from __future__ import annotations

import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

import bcrypt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..storage.models import Bank, Login, User

COOKIE = "golden_hour"
STAY_SECONDS = 24 * 3600
BANK_NAMES = {"BCB": "Byte City Bank", "DOEL": "Doel Wallet", "NEON": "Neon Bank", "OHB": "Old Harbour Bank", "SKY": "Skyline Bank"}
TRIES, TRY_WINDOW = 10, 300  # wrong passwords for one email, in seconds
_NO_PASSWORD = bcrypt.hashpw(b"nobody", bcrypt.gensalt())

router = APIRouter(prefix="/api/auth", tags=["Sign in"])
_failed: dict[str, deque[float]] = defaultdict(deque)


@dataclass(frozen=True)
class Viewer:
    user_id: int
    name: str
    role: str
    bank: str | None

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"


async def session_of(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.database.session() as session:
        yield session


Session = Annotated[AsyncSession, Depends(session_of)]


async def signed_in(session: Session, golden_hour: Annotated[str, Cookie()] = "") -> User:
    login = await session.get(Login, _hash(golden_hour)) if golden_hour else None
    if login is None or login.expires_at < time.time():
        raise HTTPException(401, "Please sign in")
    return await session.get_one(User, login.user_id)


async def viewer(session: Session, user: Annotated[User, Depends(signed_in)]) -> Viewer:
    """Checked on every request, so a suspended bank loses access at once."""
    if user.role == "OFFICER":
        bank = await session.get_one(Bank, user.bank)
        if bank.status == "SUSPENDED":
            raise HTTPException(403, "Your bank's portal access is suspended")
        if bank.status != "APPROVED" or not user.approved:
            raise HTTPException(403, "Your account is waiting for approval")
    return Viewer(user.id, user.name, user.role, user.bank)


async def admin(who: Annotated[Viewer, Depends(viewer)]) -> Viewer:
    if not who.is_admin:
        raise HTTPException(403, "Only an admin can do this")
    return who


async def officer(who: Annotated[Viewer, Depends(viewer)]) -> Viewer:
    if who.is_admin:
        raise HTTPException(403, "Only a bank officer can do this")
    return who


AnyViewer = Annotated[Viewer, Depends(viewer)]
Admin = Annotated[Viewer, Depends(admin)]
Officer = Annotated[Viewer, Depends(officer)]


class SignIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=72)

    @field_validator("email")
    @classmethod
    def tidy(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address")
        return value


class SignUp(SignIn):
    name: str = Field(min_length=2, max_length=100)
    bank: str
    password: str = Field(min_length=8, max_length=72)


@router.post("/sign-up", status_code=201)
async def sign_up(form: SignUp, session: Session) -> dict:
    bank = await session.get(Bank, form.bank)
    if bank is None:
        raise HTTPException(422, "Choose one of the five banks")
    if await session.scalar(select(User).where(User.email == form.email)):
        raise HTTPException(409, "This email already has an account")
    session.add(User(email=form.email, name=form.name, password_hash=hash_password(form.password), role="OFFICER", bank=bank.id))
    if bank.status == "NOT_JOINED":
        bank.status = "PENDING"
    await session.commit()
    return {"status": "PENDING"}


@router.post("/sign-in")
async def sign_in(form: SignIn, request: Request, response: Response, session: Session) -> dict:
    tries = _failed[form.email]
    while tries and tries[0] < time.time() - TRY_WINDOW:
        tries.popleft()
    if len(tries) >= TRIES:
        raise HTTPException(429, "Too many wrong tries. Wait a few minutes")
    user = await session.scalar(select(User).where(User.email == form.email))
    stored = user.password_hash.encode() if user else _NO_PASSWORD  # takes the same time either way
    if not bcrypt.checkpw(form.password.encode()[:72], stored) or user is None:
        tries.append(time.time())
        raise HTTPException(401, "The email or password is wrong")
    token = secrets.token_urlsafe(32)
    session.add(Login(token_hash=_hash(token), user_id=user.id, expires_at=time.time() + STAY_SECONDS))
    await session.commit()
    is_https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=STAY_SECONDS, httponly=True, samesite="lax", secure=is_https)
    return await describe(session, user)


@router.post("/sign-out")
async def sign_out(response: Response, session: Session, golden_hour: Annotated[str, Cookie()] = "") -> dict:
    if login := await session.get(Login, _hash(golden_hour)):
        await session.delete(login)
        await session.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
async def me(session: Session, user: Annotated[User, Depends(signed_in)]) -> dict:
    return await describe(session, user)


async def describe(session: AsyncSession, user: User) -> dict:
    """`access` tells the page what to show: READY, PENDING or SUSPENDED."""
    access, bank = "READY", None
    if user.role == "OFFICER":
        bank = await session.get_one(Bank, user.bank)
        if bank.status == "SUSPENDED":
            access = "SUSPENDED"
        elif bank.status != "APPROVED" or not user.approved:
            access = "PENDING"
    return {"name": user.name, "email": user.email, "role": user.role, "bank": user.bank, "bank_name": bank.name if bank else None, "access": access}


async def prepare_accounts(session: AsyncSession, admin_email: str, admin_password: str) -> None:
    """Create the five banks and the admin. A new ADMIN_PASSWORD replaces the old one and signs the admin out."""
    for bank_id, name in BANK_NAMES.items():
        if await session.get(Bank, bank_id) is None:
            session.add(Bank(id=bank_id, name=name))
    email = admin_email.strip().lower()
    if email and admin_password:
        found = await session.scalar(select(User).where(User.email == email))
        if found is None:
            session.add(User(email=email, name="Admin", password_hash=hash_password(admin_password), role="ADMIN", approved=True))
        elif found.role == "ADMIN" and not bcrypt.checkpw(admin_password.encode()[:72], found.password_hash.encode()):
            found.password_hash = hash_password(admin_password)
            await session.execute(delete(Login).where(Login.user_id == found.id))
    await session.commit()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
