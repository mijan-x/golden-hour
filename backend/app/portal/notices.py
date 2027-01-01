"""A bank's own notices, and the official documents it can read but not change."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..storage.models import Notice
from .auth import AnyViewer, Officer, Session, Viewer

router = APIRouter(prefix="/api", tags=["Notices and documents"])


class NoticeText(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


@router.get("/notices")
async def notices(who: Officer, session: Session) -> list[dict]:
    found = await session.scalars(select(Notice).where(Notice.bank == who.bank).order_by(Notice.id.desc()))
    return [_show(notice) for notice in found]


@router.post("/notices", status_code=201)
async def add(form: NoticeText, who: Officer, session: Session) -> dict:
    notice = Notice(bank=who.bank, text=form.text, written_by=who.name)
    session.add(notice)
    await session.commit()
    return _show(notice)


@router.put("/notices/{notice_id}")
async def replace(notice_id: int, form: NoticeText, who: Officer, session: Session) -> dict:
    notice = await _own(session, notice_id, who)
    notice.text, notice.written_by = form.text, who.name
    await session.commit()
    await session.refresh(notice)
    return _show(notice)


@router.delete("/notices/{notice_id}", status_code=204)
async def remove(notice_id: int, who: Officer, session: Session) -> None:
    await session.delete(await _own(session, notice_id, who))
    await session.commit()


@router.get("/documents")
async def documents(who: AnyViewer, request: Request) -> list[dict]:
    """A bank reads its own documents and the city's. An admin reads all."""
    library = request.app.state.library
    return [
        {k: d[k] for k in ("id", "issuer", "title", "effective", "replaces")} | {"replaced": d["id"] in library.replaced}
        for d in library.documents.values() if _may_read(d, who)
    ]


@router.get("/documents/{document_id}")
async def document(document_id: str, who: AnyViewer, request: Request) -> dict:
    found = request.app.state.library.documents.get(document_id)
    if found is None or not _may_read(found, who):
        raise HTTPException(404, "There is no such document")
    return found


def _may_read(found: dict, who: Viewer) -> bool:
    return who.is_admin or found["issuer"] in {who.bank, "CITY"}


async def _own(session: AsyncSession, notice_id: int, who: Viewer) -> Notice:
    notice = await session.get(Notice, notice_id)
    if notice is None or notice.bank != who.bank:
        raise HTTPException(404, "There is no such notice")
    return notice


def _show(notice: Notice) -> dict:
    return {"id": notice.id, "text": notice.text, "written_by": notice.written_by, "updated_at": notice.updated_at}
