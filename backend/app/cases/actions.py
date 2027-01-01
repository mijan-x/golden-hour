"""Starts actions once, even through time-outs, restarts and repeated events.

An action is saved before it is sent. If the bank doesn't answer we look for
the action in the city's own records before we consider sending it again.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select

from ..banks import bank_of
from ..city.client import CityError
from ..storage.models import Action, Freeze
from .statements import answer_arrived
from .work import HOLDING, Work

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 12
LIST_AGAIN_MINUTES = 2
CLOCK_TOLERANCE_MINUTES = 2
ACCEPTED, REJECTED = "ACCEPTED", "REJECTED"


async def start(work: Work, key: str, body: dict, title: str) -> Action:
    """Start an action, or return the one already started under this key."""
    found = await work.session.scalar(select(Action).where(Action.case_id == work.case.id, Action.key == key))
    if found:
        return found
    action = Action(
        run_id=work.run.id, case_id=work.case.id, key=key, type=body["type"], body=body,
        started_at=work.now.isoformat(timespec="seconds"),
    )
    work.session.add(action)
    work.note("ACTION", title, action=body["type"], request={k: v for k, v in body.items() if k != "type"})
    await work.save()
    await _send(work, action)
    return action


async def ask(work: Work, info: str, why: str) -> None:
    body = {"type": "ASK_CALLER", "info": info}
    if first := await work.messages():
        body["message_id"] = first[0].city_id
    await start(work, f"ask:{info}", body, f"Asked the caller for {info.replace('_', ' ').lower()}: {why}")


async def _send(work: Work, action: Action) -> None:
    # Saved as UNKNOWN first. If we crash before the answer, we check the city's records instead of sending twice.
    action.attempts, action.status = action.attempts + 1, "UNKNOWN"
    await work.save()
    key = f"gh-{work.run.id}-{work.case.id}-{action.key}"
    try:
        answer = await work.city.start_action(work.case.city_id, action.body, key)
    except CityError as error:
        if error.did_not_happen and action.attempts < MAX_ATTEMPTS:
            action.status = "PLANNED"
            work.note("PROBLEM", f"The bank was unavailable for {action.type}. We will try again", error=error.code)
        elif error.may_have_happened and action.attempts < MAX_ATTEMPTS:
            work.note("PROBLEM", f"No answer to {action.type}. It may have worked, so we check before repeating it", error=error.code)
        else:
            action.status, action.result = "FAILED", {"error": error.code}
            work.note("PROBLEM", f"{action.type} was not possible: {error}", error=error.code)
    else:
        action.status, action.city_id, action.ready_at = "SENT", answer["action_id"], answer["ready_at"]
    await work.save()


async def continue_unfinished(work: Work) -> None:
    """Send what never left, and settle what had no answer."""
    unknown = await work.actions("UNKNOWN")
    if unknown:
        await _settle_unknown(work, unknown)
    for action in await work.actions("PLANNED"):
        await _send(work, action)
    for action in await work.actions("SENT"):  # a result event can get lost
        if action.ready_at and work.now.isoformat() > action.ready_at:
            found = await work.city.action(action.city_id)
            if found["result"] is not None:
                await apply_result(work, action, found["result"])


async def _settle_unknown(work: Work, unknown: list[Action]) -> None:
    city_run = await work.city.run()
    city_case = next(c for c in city_run["cases"] if c["case_id"] == work.case.city_id)
    known = {action.city_id for action in await work.actions()}
    strangers = [await work.city.action(a) for a in city_case["action_ids"] if a not in known]
    for action in unknown:
        match = next((s for s in strangers if s["type"] == action.type), None)
        if match:
            strangers.remove(match)
            action.status, action.city_id, action.ready_at = "SENT", match["action_id"], match["ready_at"]
            work.note("RECOVERY", f"Found {action.type} in the city's records. It had worked, so we did not repeat it")
        elif action.type == "REQUEST_FREEZE" and not await _bank_never_got(work, action):
            continue
        else:
            action.status = "PLANNED"
            work.note("RECOVERY", f"{action.type} never reached the bank, so it is safe to send again")
    await work.save()


async def _bank_never_got(work: Work, action: Action) -> bool:
    """Settle a freeze request that had no answer. True only if we are sure that it didn't arrive."""
    account, amount, basis = (action.body[k] for k in ("account_id", "amount", "basis"))
    record = await work.city.account(account)  # costs no city time, so look here first
    known = {freeze.city_id for freeze in await work.freezes()}
    for freeze in record.get("freezes", record.get("own_freezes", [])):
        if (freeze["amount"], freeze["basis"]) == (amount, basis) and freeze["status"] in HOLDING and freeze["freeze_id"] not in known:
            work.note("RECOVERY", f"The freeze in {account} is in place, although the bank never answered. We did not repeat it")
            await apply_result(work, action, {"status": ACCEPTED, "freeze_id": freeze["freeze_id"], "kind": freeze["kind"]})
            return False

    lists = [a for a in await work.actions() if a.key.startswith(f"list:{action.key}:")]
    newest = lists[-1] if lists else None
    if newest is None or (newest.status == "DONE" and _minutes_since(work, newest.ready_at) >= LIST_AGAIN_MINUTES):
        title = "Asked the banks which freeze requests they received"
        newest = await start(work, f"list:{action.key}:{len(lists)}", {"type": "LIST_REQUESTS"}, title)
    if newest.status != "DONE":
        return newest.status == "FAILED"
    for request in newest.result["requests"]:
        is_older = _minutes_since(work, request["sent_at"]) > _minutes_since(work, action.started_at) + CLOCK_TOLERANCE_MINUTES
        if (request["account_id"], request["amount"]) != (account, amount) or is_older:
            continue
        if request["status"] == "PENDING":
            work.note_once(action.key, "RECOVERY", f"The bank has our request for {account} and is still working on it, so we don't repeat it")
        else:
            work.note("RECOVERY", f"The bank did receive our request for {account}, so we did not repeat it")
            await apply_result(work, action, request)
        return False
    return True


def _minutes_since(work: Work, moment: str) -> float:
    return (work.now - datetime.fromisoformat(moment)).total_seconds() / 60


async def apply_result(work: Work, action: Action, result: dict) -> None:
    """Save what an action achieved. Applying it twice changes nothing."""
    if action.status == "DONE":
        return
    if action.type == "ASK_CALLER":  # first, because an AI reads the answer and that can be interrupted
        await answer_arrived(work, action.body["info"], result["status"], result)
    action.status, action.result = "DONE", result
    handler = {
        "REQUEST_FREEZE": _freeze_requested, "CONFIRM_FREEZE": _freeze_confirmed,
        "RELEASE_FREEZE": _freeze_released, "ESCALATE": _approval, "SEND_CODE": _code_sent,
        "WATCH_ACCOUNT": _watching,
    }.get(action.type)
    if handler:
        await handler(work, action, result)
    await work.save()


async def _freeze_requested(work: Work, action: Action, result: dict) -> None:
    account, amount = action.body["account_id"], action.body["amount"]
    if result["status"] == REJECTED and action.key.startswith("renew:"):
        work.note("RESULT", f"The bank didn't renew the freeze in {account}: {result['reason']}", reason=result["reason"])
        return
    if result["status"] == REJECTED:
        _learn(work, account, action, result["reason"])
        return
    rule = work.policy.rule_for_document(bank_of(account), action.body["basis"])
    expires = None
    if result["kind"] == "TEMPORARY" and rule and rule.lasts_minutes:
        expires = (work.now + timedelta(minutes=rule.lasts_minutes)).isoformat(timespec="seconds")
    freeze = await work.session.scalar(
        select(Freeze).where(Freeze.run_id == work.run.id, Freeze.city_id == result["freeze_id"])
    )
    if freeze is None:
        freeze = Freeze(
            run_id=work.run.id, case_id=work.case.id, city_id=result["freeze_id"], account_id=account,
            bank=bank_of(account), amount=amount, kind=result["kind"], basis=action.body["basis"],
            evidence=action.body["evidence"], started_at=work.now.isoformat(timespec="seconds"),
        )
        work.session.add(freeze)
    freeze.status, freeze.expires_at, freeze.started_at = "ACTIVE", expires, work.now.isoformat(timespec="seconds")
    done = "renewed" if result.get("renewed") else "accepted"
    work.note("RESULT", f"{freeze.kind.title()} freeze of {amount:,} Tk in {account} {done}", freeze=freeze.city_id, expires_at=expires)


def _learn(work: Work, account: str, action: Action, reason: str) -> None:
    """The API's answer wins over our reading of a document, so remember what it taught us."""
    lesson = dict(work.fact("lessons", {}).get(account, {}))
    basis, next_step = action.body["basis"], "We look at the account again"
    if reason == "BASIS_INVALID":
        lesson["refused"] = [*lesson.get("refused", []), basis]
        next_step = f"We no longer cite {basis} here"
    elif reason == "POLICE_REPORT_REQUIRED":
        lesson["extra"], next_step = [*lesson.get("extra", []), "POLICE_REPORT"], "We ask the caller for the police report"
    elif reason == "EVIDENCE_MISSING":
        lesson["extra"], next_step = [*lesson.get("extra", []), "STATEMENT", "ACCOUNT_CHECK"], "We add a statement and an account check"
    elif reason == "OVER_LIMIT":
        lesson["max_request"], next_step = action.body["amount"] // 2, "We ask for a smaller amount"
    elif reason == "WRONG_CHANNEL":
        lesson["flip_channel"], next_step = not lesson.get("flip_channel", False), "We use the other channel"
    elif reason == "DUPLICATE_REQUEST":
        lesson["blocked"], next_step = True, "The bank takes no second request, so we stop asking"
    lesson["rejections"] = lesson.get("rejections", 0) + 1
    work.remember_in("lessons", account, lesson)
    work.note("RESULT", f"The bank rejected the freeze in {account}: {reason}. {next_step}", reason=reason, documents=[basis])


async def _freeze_by_id(work: Work, city_id: str) -> Freeze | None:
    return await work.session.scalar(select(Freeze).where(Freeze.run_id == work.run.id, Freeze.city_id == city_id))


async def _freeze_confirmed(work: Work, action: Action, result: dict) -> None:
    freeze = await _freeze_by_id(work, action.body["freeze_id"])
    if result["status"] == ACCEPTED and freeze:
        freeze.kind, freeze.status, freeze.basis, freeze.expires_at = "PERMANENT", "ACTIVE", action.body["basis"], None
        work.note("RESULT", f"The freeze of {freeze.amount:,} Tk in {freeze.account_id} is now permanent", documents=[freeze.basis])
        return
    reason = result.get("reason", "")
    if reason == "FREEZE_ENDED" and freeze:
        freeze.status = "LAPSED"
    if reason == "POLICE_REPORT_REQUIRED":
        work.remember_in("confirm_needs_police", action.body["freeze_id"], True)
    work.note("RESULT", f"The bank didn't confirm freeze {action.body['freeze_id']}: {reason}", reason=reason)


async def _freeze_released(work: Work, action: Action, result: dict) -> None:
    freeze_id = action.body["freeze_id"]
    freeze = await _freeze_by_id(work, freeze_id)
    if result["status"] == ACCEPTED:
        if freeze:
            freeze.status = "RELEASED"
        work.note("RESULT", f"Freeze {freeze_id} was lifted", freeze=freeze_id)
    else:
        work.note("RESULT", f"The bank refused to lift freeze {freeze_id}: {result['reason']}", reason=result["reason"])


async def _approval(work: Work, action: Action, result: dict) -> None:
    account = action.body["account_id"]
    if result["status"] == "APPROVED":
        work.remember_in("approvals", account, {"id": result["evidence_id"], "amount": result["amount"]})
        work.note("RESULT", f"The duty manager approved up to {result['amount']:,} Tk in {account}", evidence=[result["evidence_id"]])
    else:
        work.remember_in("approvals", account, {"refused": result.get("reason")})
        work.note("RESULT", f"Approval for {account} was refused: {result.get('reason')}", reason=result.get("reason"))


async def _code_sent(work: Work, action: Action, result: dict) -> None:
    work.remember_in("codes", action.body["account_id"], result["code"])
    work.note("RESULT", f"A one-time code went to the phone registered on {action.body['account_id']}")


async def _watching(work: Work, action: Action, result: dict) -> None:
    work.remember_in("watches", result["account_id"], result["ends_at"])
    work.note("RESULT", f"Watching {result['account_id']} until {result['ends_at'][11:16]}")


def holding(freezes: list[Freeze]) -> list[Freeze]:
    return [freeze for freeze in freezes if freeze.status in HOLDING]
