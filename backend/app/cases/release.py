"""Handles a request to lift a freeze. Owning the account is not enough.

The caller may be an innocent shopkeeper or a member of the crew. Both say the
money is theirs, so the records decide, not the words.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from ..banks import bank_of
from ..city import clock
from ..fraud.assessment import Assessment, Context, assess
from ..fraud.corrections import weigh_corrections
from ..fraud.tracer import Flow, Node, Tracer
from ..storage.models import Case
from . import actions
from .theft import CLOSING_MARGIN, close_case
from .wording import say
from .work import WAITING, Work

RELEASE_BELOW = 20
SIM_HOURS = 72
FROZEN = {"ACTIVE", "STARTING", "UNDER_REVIEW"}


async def frozen_accounts(city, accounts: list[str]) -> list[dict]:
    """The accounts among these that have a freeze on them now."""
    records = [await city.account(account) for account in accounts]
    return [r for r in records if any(f["status"] in FROZEN for f in r.get("freezes", []))]


async def advance(work: Work) -> None:
    if not work.fact("freeze"):
        await _choose_freeze(work)
    if work.minutes_left <= CLOSING_MARGIN:
        await _finish(work, released=False, why="The run was ending before the checks were complete, so the freeze stays")
        return
    if not await _caller_is_entitled(work):
        return
    await actions.ask(work, "SOURCE_OF_MONEY", "a release needs to know where the money came from")
    if "SOURCE_OF_MONEY" not in work.fact("asked", {}):
        return

    release = next((a for a in await work.actions() if a.type == "RELEASE_FREEZE"), None)
    if release is None:
        await _decide(work)
    elif release.status == "DONE":
        accepted = release.result["status"] == "ACCEPTED"
        await _finish(work, released=accepted, why="" if accepted else f"The bank refused the release: {release.result.get('reason')}")
    elif release.status == "FAILED":
        await _finish(work, released=False, why="The release could not be sent to the bank")


async def _choose_freeze(work: Work) -> None:
    account = work.fact("account")
    record = await work.city.account(account)
    freeze = max((f for f in record["freezes"] if f["status"] in FROZEN), key=lambda f: f["amount"])
    work.remember("freeze", freeze)
    work.involve(bank_of(account))
    work.note("LOOKUP", f"{freeze['amount']:,} Tk is frozen in {account} under {freeze['basis'] or 'no named document'}", evidence=[account])
    await work.save()


async def _caller_is_entitled(work: Work) -> bool:
    """A full check, as CN-02 asks: own the account, or know the code and the recent activity."""
    account = work.fact("account")
    first = (await work.messages())[0]
    if account in first.customer["accounts"]:
        work.note_once("identity", "CHECK", f"The caller is logged in as the owner of {account}", documents=["CN-02"])
        return True

    record = await work.city.account(account)
    changed = record.get("sim_changed")
    sim_is_new = bool(changed) and work.now - _aware(changed, work.now) <= timedelta(hours=SIM_HOURS)
    await actions.ask(work, "RECENT_ACTIVITY", "the caller doesn't own this account, so they must show they know it")
    if not sim_is_new:
        sent = await actions.start(work, f"code:{account}", {"type": "SEND_CODE", "account_id": account}, f"Sent a one-time code to the phone of {account}")
        if sent.status != "DONE":
            return False
        await actions.ask(work, "ONE_TIME_CODE", "only the phone's owner can know it")
    asked = work.fact("asked", {})
    if "RECENT_ACTIVITY" not in asked or (not sim_is_new and "ONE_TIME_CODE" not in asked):
        return False

    code_ok = not sim_is_new and work.fact("codes", {}).get(account) in {s["reading"].get("code") for s in work.statements}
    knows = await _knows_activity(work, account)
    unsure = ["The SIM changed in the last 72 hours, so a code would prove nothing"] if sim_is_new else []
    if knows and (code_ok or sim_is_new):
        work.note_once("identity", "CHECK", "The caller passed the full identity check", documents=["CN-02"], unsure=unsure)
        return True
    await _finish(work, released=False, why="The caller doesn't own the account and didn't pass the identity check", unsure=unsure)
    return False


async def _knows_activity(work: Work, account: str) -> bool:
    said = [s["reading"] for s in work.statements if s["info"] == "RECENT_ACTIVITY"]
    transfers = await work.city.account_transfers(account)
    amounts, refs = {t["amount"] for t in transfers[:20]}, {t["ref"] for t in transfers[:20]}
    return any(r.get("amount") in amounts or refs & set(r.get("transfer_ids") or []) for r in said)


async def _decide(work: Work) -> None:
    account, freeze = work.fact("account"), work.fact("freeze")
    record, transfers = await work.city.account(account), await work.city.account_transfers(account)
    payment = _frozen_payment(transfers, freeze["amount"])
    statement = next((s for s in reversed(work.statements) if s["info"] == "SOURCE_OF_MONEY"), None)
    if payment is None:
        await _finish(work, released=False, why="No incoming payment explains the frozen amount, so we can't show that the freeze is wrong")
        return

    node = Node(account, bank_of(account), depth=1)
    node.record, node.transfers = record, transfers
    node.received[payment["ref"]] = Flow(payment["ref"], payment["at"], payment["amount"], payment["other"], account, node.bank)
    node.sent = await Tracer(work.city, None).stolen_outflows(node)
    ordinary = work.policy.ordinary(node.bank, record["type"])
    assessment = assess(node, Context(now=work.now, ordinary=ordinary))
    await weigh_corrections(work.session, assessment, node)
    await _weigh_open_theft(work, assessment, account, payment["ref"])
    _compare_statement(assessment, statement, payment, transfers, record)

    rule = work.policy.release_rule(node.bank)
    evidence = {"ACCOUNT_CHECK": [account], "TRACE": [payment["ref"]], "STATEMENT": [statement["id"]] if statement else []}
    lacking = [kind for kind in rule.evidence if not evidence[kind]]
    release = assessment.score < RELEASE_BELOW and not lacking
    receipt = assessment.receipt()
    work.note(
        "DECISION", f"{'Lift' if release else 'Keep'} the freeze of {freeze['amount']:,} Tk in {account}", account=account,
        reason="The records support the caller" if release else (f"{rule.document} also needs: {', '.join(lacking)}" if lacking else "The records don't support the caller"),
        **receipt, documents=[rule.document], rule=rule.quote, evidence=sum(evidence.values(), []),
        rejected_options=["Lift it because the caller owns the account: the crew own their accounts too"] if not release else ["Keep it to be safe: a wrong freeze harms an honest person for as long as it lasts"],
    )
    await work.save()
    if not release:
        await _finish(work, released=False, why="The records don't support lifting the freeze")
        return
    reason = "; ".join(s.reason for s in assessment.signals if s.points < 0) or "The account shows no sign of fraud"
    await actions.start(
        work, f"release:{freeze['freeze_id']}",
        {"type": "RELEASE_FREEZE", "freeze_id": freeze["freeze_id"], "reason": reason, "evidence": sum((evidence[k] for k in rule.evidence), [])},
        f"Asked {node.bank} to lift the freeze in {account}",
    )


def _frozen_payment(transfers: list[dict], amount: int) -> dict | None:
    """The incoming payment that the freeze holds: the same amount, or the nearest larger one."""
    incoming = [t for t in transfers if t["dir"] == "IN" and t["other_bank"] != "CASH"]
    exact = [t for t in incoming if t["amount"] == amount]
    larger = sorted((t for t in incoming if t["amount"] > amount), key=lambda t: t["amount"])
    return (exact or larger or sorted(incoming, key=lambda t: -t["amount"]) or [None])[0]


async def _weigh_open_theft(work: Work, assessment: Assessment, account: str, ref: str) -> None:
    thefts = await work.session.scalars(select(Case).where(Case.run_id == work.run.id, Case.kind == "THEFT"))
    for theft in thefts:
        flows = theft.facts.get("map", {}).get("flows", [])
        found = theft.facts.get("map", {}).get("accounts", {}).get(account)
        if found and any(flow["ref"] == ref for flow in flows) and found["verdict"] == "INVOLVED":
            assessment.add("TRACED_HERE", 30, f"Case {theft.city_id} traced stolen money into this account")
            work.remember("related_case", theft.id)


def _compare_statement(assessment: Assessment, statement: dict | None, payment: dict, transfers: list[dict], record: dict) -> None:
    if statement is None:
        assessment.unsure.append("The caller didn't explain where the money came from")
        return
    source = statement["reading"].get("money_source", "NOT_SAID")
    arrived = clock.parse(payment["at"])
    earlier = [t for t in transfers if t["dir"] == "IN" and t.get("other") == payment["other"] and clock.parse(t["at"]) < arrived]
    if source == "SALARY" and not earlier:
        assessment.add("FALSE_SALARY", 35, "The caller calls it a salary, but this payer had never paid the account before")
    elif source in {"SALARY", "RENT", "FAMILY"} and earlier:
        assessment.add("STORY_FITS", -25, f"The same payer paid this account {len(earlier)} times before, as the caller says")
    elif source == "SALE" and record["type"].upper() == "BUSINESS":
        assessment.add("STORY_FITS", -15, "The caller says it was a sale, and this is a business account")
    elif source == "SALE":
        assessment.add("ODD_SALE", 8, "The caller says it was a sale, but this isn't a business account")
    elif source == "NOT_SAID":
        assessment.unsure.append("The caller's answer doesn't say where the money came from")
    claimed = statement["reading"].get("amount")
    if claimed and claimed != payment["amount"]:
        assessment.unsure.append(f"The caller says {claimed:,} Tk, but the record shows {payment['amount']:,} Tk")


async def _finish(work: Work, released: bool, why: str, unsure: list[str] | None = None) -> None:
    if not released and await work.actions(*WAITING) and work.minutes_left > CLOSING_MARGIN:
        unsent = [a for a in await work.actions(*WAITING) if a.type == "RELEASE_FREEZE"]
        if unsent:
            return
    first = (await work.messages())[0]
    language = (first.reading or {}).get("language", "en")
    freeze, account = work.fact("freeze"), work.fact("account")
    owner = account in first.customer["accounts"]
    if released:
        text = say("released", language, frozen=freeze["amount"]) if owner else say("other_owner", language)
        report = f"Freeze {freeze['freeze_id']} of {freeze['amount']:,} Tk in {account} was lifted. The records support the customer."
    else:
        text = say("release_refused" if owner else "private", language)
        report = f"Freeze {freeze['freeze_id']} of {freeze['amount']:,} Tk in {account} stays. {why}."
    if unsure:
        report += " Unsure: " + "; ".join(unsure) + "."
    evidence = [account, *work.statement_ids()]
    await close_case(work, "RELEASED" if released else "RELEASE_REFUSED", text, report, evidence)


def _aware(value: str, now):
    moment = clock.parse(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=now.tzinfo)


