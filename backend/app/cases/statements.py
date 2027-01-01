"""Saves what a caller tells us, and checks it against the bank records."""

from __future__ import annotations

import re

from ..ai.reader import find_amount
from .work import Work

NEEDS_NO_AI = {"TRANSACTION_ID", "ONE_TIME_CODE"}


async def answer_arrived(work: Work, info: str, status: str, answer: dict) -> None:
    """Handle an ASK_CALLER result or a CALLER_UPDATE."""
    asked = info.replace("_", " ").lower()
    if status != "AVAILABLE":
        work.remember_in("asked", info, status)
        later = "will send it later if they get it" if status == "LATER" else "doesn't have it"
        work.note("RESULT", f"The caller {later}: {asked}")
        return
    if any(s["id"] == answer["evidence_id"] for s in work.statements):
        return

    files = answer.get("attachments") or []
    await work.save()  # never hold the database while the AI reads
    if info in NEEDS_NO_AI and not files:
        reading = _read_plainly(answer["text"])
    else:
        pdfs = [await work.city.file(f["url"]) for f in files]
        first = (await work.messages())[0].text
        reading = await work.services.reader.read_statement(work.subject, info, answer["text"], pdfs, first)

    statement = {
        "id": answer["evidence_id"], "info": info, "text": answer["text"],
        "files": [f["id"] for f in files], "reading": reading,
    }
    if info == "POLICE_REPORT":
        statement["matches"], check = _matches_records(work, statement)
        work.note("CHECK", check, evidence=statement["files"] or [statement["id"]], reading=reading)
    else:
        work.note("STATEMENT", f"Caller's {asked}: {reading['summary']}", evidence=[statement["id"]], text=answer["text"], translation=reading.get("translation"), files=statement["files"])
    work.remember("statements", [*work.statements, statement])
    work.remember_in("asked", info, "AVAILABLE" if statement.get("matches", True) else "MISMATCH")


def _read_plainly(text: str) -> dict:
    code = re.search(r"\b\d{4,8}\b", text)
    return {
        "story": "UNCLEAR", "amount": find_amount(text), "payment_count": None, "code": code.group() if code else None,
        "transfer_ids": [t.upper() for t in re.findall(r"TX-\d+", text, re.IGNORECASE)], "account_ids": [],
        "summary": text[:160],
    }


def _matches_records(work: Work, statement: dict) -> tuple[bool, str]:
    """A report counts only if its transfer and amount agree with the bank's records."""
    if not statement["files"]:
        return False, "The caller wrote about a police report but sent no file"
    reading, stolen = statement["reading"], work.fact("stolen", [])
    ids, amounts = {t["ref"] for t in stolen}, {t["amount"] for t in stolen} | {sum(t["amount"] for t in stolen)}
    named = set(reading.get("transfer_ids") or [])
    if named and not named & ids:
        return False, f"The police report names {', '.join(sorted(named))}, which isn't the stolen payment"
    if reading.get("amount") is not None and reading["amount"] not in amounts:
        return False, f"The police report says {reading['amount']:,} Tk, but the records show {sum(t['amount'] for t in stolen):,} Tk"
    if not named and reading.get("amount") is None:
        return True, "The police report couldn't be read fully. We send it and let the bank decide"
    return True, "The police report agrees with the bank records"
