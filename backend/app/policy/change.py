"""Reads a bank's new rule in the middle of a run."""

from __future__ import annotations

import json

from ..ai.llm import Llm, LlmUnavailable, Subject
from .rules import PolicyBook

_EVIDENCE = {"type": "array", "items": {"type": "string", "enum": ["TRACE", "ACCOUNT_CHECK", "STATEMENT"]}}
_LIMIT = {"type": ["integer", "null"]}
_CLOCK = {"type": ["string", "null"], "description": "HH:MM in 24-hour time"}
_RULE = {
    "type": "object",
    "properties": {
        "document": {"type": "string", "description": "The id to cite as the basis"},
        "kind": {"type": "string", "enum": ["PERMANENT", "TEMPORARY"], "description": "TEMPORARY only if a new freeze ends by itself after a stated time"},
        "evidence": {**_EVIDENCE, "description": "Needed in every freeze request"},
        "max_amount": {**_LIMIT, "description": "The rule can't be used above this amount"},
        "max_per_request": {**_LIMIT, "description": "Most in one request, when more requests are allowed"},
        "can_repeat": {"type": "boolean", "description": "May one case send another request for the same account?"},
        "approval_above": {**_LIMIT, "description": "Needs a manager's approval above this amount"},
        "police_report_above": {**_LIMIT, "description": "The request needs a police report above this amount. 0 means always"},
        "night_from": _CLOCK,
        "night_to": _CLOCK,
        "lasts_minutes": {**_LIMIT, "description": "For a TEMPORARY freeze"},
        "confirm_evidence": _EVIDENCE,
        "confirm_police_report_above": {**_LIMIT, "description": "Confirming needs a police report above this amount"},
        "quote": {"type": "string", "description": "The deciding clauses in under 30 words, with their numbers"},
    },
    "required": ["document", "kind", "evidence", "can_repeat", "quote"],
}
_FORM = {
    "type": "object",
    "properties": {
        "freeze": {"type": "array", "items": _RULE},
        "release": {
            "type": ["object", "null"],
            "properties": {"document": {"type": "string"}, "evidence": _EVIDENCE, "quote": {"type": "string"}},
        },
        "summary": {"type": "string", "description": "What changed, in one sentence"},
    },
    "required": ["freeze", "release", "summary"],
}
_SYSTEM = """You turn a bank's fraud document into exact rules for a program.
TRACE is the transfer that brought the money. ACCOUNT_CHECK is a look at the receiving account. STATEMENT is what the caller told us.
You also get the bank's present rule as JSON. The new document often changes one thing and leaves the rest.
Start from the present rule, change exactly what the document changes, and put the new document's id in it.
Limits that it doesn't mention stay as they are. Old freezes that must be confirmed again don't make new freezes temporary.
Give release as null unless the document says what evidence a release needs."""


async def read_rule_change(
    llm: Llm, run_id: int, event: dict, text: str | None, pdf: bytes | None, earlier: list[dict]
) -> dict:
    """The change to save for this run. Without the LLM we keep the old conditions under the new id."""
    bank, document, withdrawn = event["bank"], event["document"]["id"], event["withdrawn"]
    change = {"bank": bank, "withdrawn": withdrawn, "document": document}
    present = [r for r in PolicyBook.for_run(earlier).banks[bank]["freeze"] if r["document"] == withdrawn]
    prompt = f"Document id: {document}\nIt replaces: {withdrawn}\nPresent rule: {json.dumps(present)}\n\n{text or 'See the file.'}"
    try:
        found = await llm.fill_form("read new rule", Subject(run_id), _SYSTEM, prompt, _FORM, [pdf] if pdf else None)
        for rule in found["freeze"]:
            if rule["kind"] == "TEMPORARY" and not rule.get("lasts_minutes"):
                rule["kind"] = "PERMANENT"
        change |= {"freeze": found["freeze"], "release": found["release"], "summary": found["summary"]}
    except LlmUnavailable:
        change["summary"] = "The AI was not available, so the old conditions are kept under the new document"
    if not change.get("freeze"):
        change["freeze"] = [{**rule, "document": document} for rule in present]
    return change
