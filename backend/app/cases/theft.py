"""Handles one reported theft, from the first message to the final report.

`advance` can run at any moment and any number of times. It looks at what is
known now and does whatever should happen next. Nothing depends on where it
stopped last time, which is why a restart in the middle of a run is harmless.
"""

from __future__ import annotations

from datetime import timedelta
from difflib import SequenceMatcher
from itertools import combinations

from sqlalchemy import select

from ..city import clock
from ..city.client import CityError
from ..fraud.assessment import Assessment, Context, assess
from ..fraud.corrections import apply_corrections, load_corrections
from ..fraud.tracer import Node, Trace, Tracer
from ..policy.rules import FreezePlan, FreezeRule
from ..storage.models import Case, Freeze, Message
from . import actions
from .links import link_cases
from .wording import say
from .work import WAITING, Work

THEFT_STORIES = {"UNAUTHORISED", "DECEIVED"}
SMALLEST_FREEZE = 100
WATCH_MINUTES = 30
SETTLE_MINUTES = 14  # how long to keep looking when nothing more can be frozen
UNSURE_MINUTES = 32  # longer while a suspect still has the money, because its next move can decide the case
CLOSING_MARGIN = 3  # close before the run ends, because nothing works afterwards
# Renew after 30% of the time that the document promises. A bank can end a freeze sooner than its document says,
# and a renewal itself takes about 6 minutes.
RENEW_AFTER = 0.3
NO_REPORT = {"NONE", "MISMATCH"}  # answers that can never make a temporary freeze permanent
SEARCH_BACK = timedelta(hours=36)
SPLIT_WINDOW = timedelta(hours=3)  # payments of one theft come close together


async def advance(work: Work) -> None:
    stolen = await _find_stolen_payments(work)
    if not stolen:
        return
    if await _close_if_duplicate(work, stolen):
        return
    await actions.ask(work, "HOW_IT_HAPPENED", "it shows whether this is a theft, and some banks need a statement")
    trace = await _follow_the_money(work, stolen)
    await _watch_suspects(work, trace)
    await _freeze_stolen_money(work, trace)
    await secure_freezes(work)
    await _undo_wrong_freezes(work, trace)
    await _close_if_finished(work, trace)


# 1. Which payment was stolen?


async def _find_stolen_payments(work: Work) -> list[dict]:
    why_not = "The caller gave no transaction id and no amount"
    message = (await work.messages())[0]
    if work.fact("searched") != len(work.statements):  # every new answer can point to more payments
        found = await find_payments(work.city, message, [s["reading"] for s in work.statements], work.now)
        why_not = found["why_not"] or why_not
        if len(found["payments"]) > len(work.fact("stolen", [])):
            work.case.facts.update(payment_facts(found))
        work.remember("searched", len(work.statements))
        work.remember("why_not", why_not)
    if stolen := work.fact("stolen"):
        for payment in stolen:
            work.involve(payment["from_bank"], payment["to_bank"])
            work.note_once(
                payment["ref"], "LOOKUP", f"Found the payment: {payment['amount']:,} Tk from {payment['from_account']} to {payment['to_account']}",
                evidence=[payment["ref"]], how=work.fact("found_how"), unsure=work.fact("found_unsure"),
            )
        await work.save()
        return stolen

    why_not = work.fact("why_not", why_not)
    if other := await case_by_description(work.session, work.run.id, message, besides=work.case.id):
        await _close_as_duplicate(work, other, "It names the same owner and the same amount")
        return []
    await actions.ask(work, "TRANSACTION_ID", why_not)
    await actions.ask(work, "AMOUNT_AND_TIME", why_not)
    asked = work.fact("asked", {})
    answered = {"TRANSACTION_ID", "AMOUNT_AND_TIME"} <= set(asked) and "LATER" not in asked.values()
    if (answered and not await work.actions(*WAITING)) or work.minutes_left <= CLOSING_MARGIN:
        await _close(work, "REJECTED", "not_found", f"The payment could not be identified. {why_not}", [])
    return []


def payment_facts(found: dict) -> dict:
    """What a case must know about its payment. Empty if the payment wasn't found."""
    if not found["payments"]:
        return {}
    return {
        "stolen": found["payments"], "owner_writes": found["owner_writes"],
        "found_how": found["how"], "found_unsure": found["unsure"],
    }


async def find_payments(city, message: Message, readings: list[dict], now) -> dict:
    """Use the ids the caller gave. Without one, look for the amount in their own accounts."""
    own = message.customer["accounts"]
    told = [message.reading or {}, *readings]
    ids = [message.transfer_ref] if message.transfer_ref else []
    for reading in told:
        ids += reading.get("transfer_ids") or []
    payments = []
    for ref in dict.fromkeys(ids):
        try:
            payments.append(await city.transfer(ref))
        except CityError as error:
            if error.code != "TRANSFER_NOT_FOUND":
                raise
    payments = [p for p in payments if p["to_account"] != "CASH" and p["to_account"] not in own]
    amounts = list(dict.fromkeys(r["amount"] for r in reversed(told) if r.get("amount")))
    if payments:
        owner_writes = all(p["from_account"] in own for p in payments)
        unsure = [] if owner_writes else ["The caller doesn't own the account that paid, so we tell them nothing private"]
        how, more = "The caller gave the transaction id", []
        if owner_writes:
            more = await _other_stolen_payments(city, payments, amounts, max((r.get("payment_count") or 0 for r in told), default=0))
        if more:
            how += ", and described more payments than that one"
            unsure.append("We found the other payments by amount and time, among payments to accounts that the owner had never paid")
        return {"payments": payments + more, "owner_writes": owner_writes, "how": how, "unsure": unsure, "why_not": ""}

    nothing = {"payments": [], "owner_writes": True, "how": "", "unsure": []}
    if not amounts:
        return nothing | {"why_not": "The caller gave no transaction id and no amount"}
    recent, known = [], set()
    for account in own:
        for t in await city.account_transfers(account):
            is_recent = now - clock.parse(t["at"]) <= SEARCH_BACK
            if not is_recent and t["dir"] == "OUT":
                known.add(t.get("other"))
            if t["dir"] == "OUT" and is_recent and t["other_bank"] != "CASH" and t.get("other") not in own:
                recent.append(t)
    for amount in amounts:
        for margin, how in ((0, "The amount fits exactly one recent payment"), (0.1, "The amount is close to exactly one recent payment")):
            near = [t for t in recent if abs(t["amount"] - amount) <= margin * amount]
            if len(near) == 1:
                unsure = ["We matched the payment by its amount, because the caller gave no transaction id"]
                return {"payments": [await city.transfer(near[0]["ref"])], "owner_writes": True, "how": how, "unsure": unsure, "why_not": ""}
            if len(near) > 1:
                return nothing | {"why_not": f"{len(near)} recent payments fit {amount:,} Tk"}
        several = _only_group([t for t in recent if t.get("other") not in known], amount) if any((r.get("payment_count") or 0) > 1 for r in told) else []
        if several:
            unsure = ["We matched the payments by their total, because the caller gave no transaction id"]
            found = [await city.transfer(t["ref"]) for t in several]
            return {"payments": found, "owner_writes": True, "how": "Several recent payments add up to the amount", "unsure": unsure, "why_not": ""}
    return nothing | {"why_not": f"No recent payment fits {amounts[0]:,} Tk"}


async def _other_stolen_payments(city, named: list[dict], amounts: list[int], count: int) -> list[dict]:
    """Thieves often split the money. Look for the rest if the caller describes more than the payment they named."""
    total = sum(p["amount"] for p in named)
    missing = max(amounts, default=0) - total
    if missing < 0.02 * total and count <= len(named):
        return []
    account, moment = named[0]["from_account"], clock.parse(named[0]["at"])
    transfers = await city.account_transfers(account)
    known = {t.get("other") for t in transfers if moment - clock.parse(t["at"]) > SPLIT_WINDOW}
    refs = {p["ref"] for p in named}
    candidates = sorted(
        (
            t for t in transfers
            if t["dir"] == "OUT" and t["other_bank"] != "CASH" and t["ref"] not in refs and t.get("other") not in known
            and abs(clock.parse(t["at"]) - moment) <= SPLIT_WINDOW
        ),
        key=lambda t: abs(clock.parse(t["at"]) - moment),
    )
    chosen = _adding_up_to(candidates[:12], missing) if missing > 0 else []
    if not chosen and count > len(named):
        chosen = candidates[:count - len(named)]
    return [await city.transfer(t["ref"]) for t in chosen]


def _only_group(transfers: list[dict], amount: int) -> list[dict]:
    """Payments close in time that make up the amount, if only one group does. Otherwise we ask, and never guess."""
    groups = [
        group for size in range(2, 5) for group in combinations(transfers[:12], size)
        if abs(sum(t["amount"] for t in group) - amount) <= 0.02 * amount
        and max(clock.parse(t["at"]) for t in group) - min(clock.parse(t["at"]) for t in group) <= SPLIT_WINDOW
    ]
    return list(groups[0]) if len(groups) == 1 else []


def _adding_up_to(transfers: list[dict], amount: int) -> list[dict]:
    for size in range(1, 5):
        for group in combinations(transfers, size):
            if abs(sum(t["amount"] for t in group) - amount) <= 0.02 * amount:
                return list(group)
    return []


async def case_for_payments(session, run_id: int, refs: set[str], besides: int | None = None) -> Case | None:
    """The earliest case about the same stolen payment."""
    cases = await session.scalars(select(Case).where(Case.run_id == run_id, Case.kind == "THEFT").order_by(Case.id))
    for case in cases:
        if case.id != besides and refs & {p["ref"] for p in case.facts.get("stolen", [])}:
            return case
    return None


async def case_by_description(session, run_id: int, message: Message, besides: int | None = None) -> Case | None:
    """Relatives often write first, or as well, and can't give an id. Match the owner and the amount instead."""
    reading = message.reading or {}
    if not reading.get("about_someone_else"):
        return None
    cases = await session.scalars(select(Case).where(Case.run_id == run_id, Case.kind == "THEFT").order_by(Case.id))
    for case in cases:
        payments = case.facts.get("stolen", [])
        if case.id == besides or not payments:
            continue
        if {p["from_account"] for p in payments} & set(reading.get("account_ids") or []):
            return case
        owner = await session.scalar(select(Message).where(Message.case_id == case.id).order_by(Message.id).limit(1))
        amounts = {p["amount"] for p in payments} | {sum(p["amount"] for p in payments)}
        if reading.get("amount") in amounts and _same_name(reading.get("owner_name"), owner.customer["name"]):
            return case
    return None


def _same_name(one: str | None, two: str) -> bool:
    """Bangla names have many Latin spellings, such as Rahima and Roheema."""
    return bool(one) and SequenceMatcher(None, one.lower(), two.lower()).ratio() >= 0.75


async def _close_if_duplicate(work: Work, stolen: list[dict]) -> bool:
    other = await case_for_payments(work.session, work.run.id, {p["ref"] for p in stolen}, besides=work.case.id)
    if other is None or other.id > work.case.id or await work.freezes():
        return False
    await _close_as_duplicate(work, other, "It is about the same payment", [stolen[0]["ref"]])
    return True


async def _close_as_duplicate(work: Work, other: Case, why: str, evidence: list[str] | None = None) -> None:
    work.remember("duplicate_of", other.id)
    await _close(work, "DUPLICATE", "duplicate", f"Case {other.city_id} already covers this theft. {why}.", evidence or work.statement_ids())


# 2. Where did it go, and who is involved?


def _story(work: Work, message: Message) -> str:
    """The newest clear account of what happened."""
    first = (message.reading or {}).get("story", "UNCLEAR")
    for statement in reversed(work.statements):
        story = statement["reading"].get("story", "UNCLEAR")
        if story != "UNCLEAR":
            return "CONFLICT" if story == "DISPUTE" and first in THEFT_STORIES else story
    return first


def _story_repeated(work: Work, message: Message) -> bool:
    told = {(message.reading or {}).get("story")} & THEFT_STORIES
    later = {s["reading"].get("story") for s in work.statements if s["info"] == "HOW_IT_HAPPENED"} & THEFT_STORIES
    return bool(told and later)


async def _follow_the_money(work: Work, stolen: list[dict]) -> Trace:
    async with work.city.one_trace_at_a_time:
        return await _trace(work, stolen)


async def _trace(work: Work, stolen: list[dict]) -> Trace:
    message = (await work.messages())[0]
    story, now, policy = _story(work, message), work.now, work.policy
    repeated = _story_repeated(work, message)
    corrections = await load_corrections(work.session)
    await work.save()

    def judge(node: Node, trace: Trace) -> Assessment:
        senders = {flow.from_account for flow in node.received.values()}
        suspects = [
            s.assessment for a in senders if (s := trace.nodes.get(a)) and s.assessment and s.assessment.verdict == "INVOLVED"
        ]
        phones = frozenset(n.record["phone"] for n in trace.nodes.values() if n is not node and n.record.get("phone"))
        result = assess(node, Context(
            now=now, ordinary=policy.ordinary(node.bank, node.record.get("type", "")),
            story=story, story_repeated=repeated, sender_is_suspect=bool(suspects),
            sender_passed_it_on=any("LEFT_QUICKLY" in s.codes for s in suspects), phones_in_trace=phones,
        ))
        apply_corrections(result, node, corrections)
        return result

    held: dict[str, int] = {}
    for freeze in actions.holding(await work.freezes()):
        held[freeze.account_id] = held.get(freeze.account_id, 0) + freeze.amount
    trace = await Tracer(work.city, judge, held, await _claimed_by_other_cases(work)).trace(stolen, set(message.customer["accounts"]))
    for node in trace.nodes.values():
        work.involve(node.bank)
        receipt = node.assessment.receipt()
        titles = {
            "INVOLVED": f"{node.account} looks involved in the theft ({receipt['score']}/100)",
            "UNSURE": f"{node.account} might be involved, but that isn't proven",
            "INNOCENT": f"{node.account} looks innocent, so its money stays free",
        }
        work.note_once(
            node.account, "ASSESSMENT", titles[receipt["verdict"]], account=node.account, **receipt,
            account_type=node.record.get("type", ""), evidence=[*node.received, node.account], stolen_money_received=node.stolen_in, still_there=node.remaining,
        )
    if trace.not_followed:
        work.note_once(
            "limit", "PROBLEM", f"The money spread too far to follow all of it. We didn't follow {sum(trace.not_followed.values()):,} Tk",
            evidence=sorted(trace.not_followed), unsure=["The map is not complete"],
        )
    work.remember("map", _map(trace))
    await link_cases(work)
    await work.save()
    return trace


async def _claimed_by_other_cases(work: Work) -> dict[str, int]:
    """Victims can share a suspect. Each Taka that left belongs to one of them: the one whose case counted it first."""
    others = await work.session.scalars(
        select(Case).where(Case.run_id == work.run.id, Case.kind == "THEFT", Case.id != work.case.id),
        execution_options={"populate_existing": True},
    )
    claimed: dict[str, int] = {}
    for case in others:
        for flow in case.facts.get("map", {}).get("flows", []) if case.outcome != "DUPLICATE" else []:
            claimed[flow["ref"]] = claimed.get(flow["ref"], 0) + flow["amount"]
    return claimed


def _map(trace: Trace) -> dict:
    return {
        "flows": [vars(flow) for flow in trace.flows],
        "accounts": {
            n.account: {"bank": n.bank, "verdict": n.assessment.verdict, "score": n.assessment.score, "remaining": n.remaining}
            for n in trace.nodes.values()
        },
        "cashed_out": trace.cashed_out,
        "not_followed": sum(trace.not_followed.values()),
    }


async def _watch_suspects(work: Work, trace: Trace) -> None:
    for node in trace.nodes.values():
        if node.remaining >= SMALLEST_FREEZE and not node.assessment.is_innocent:
            await actions.start(
                work, f"watch:{node.account}",
                {"type": "WATCH_ACCOUNT", "account_id": node.account, "minutes": WATCH_MINUTES},
                f"Watch {node.account}, so that we hear at once if the money moves again",
            )


# 3. Freeze it


async def _freeze_stolen_money(work: Work, trace: Trace) -> None:
    involved = [n for n in trace.nodes.values() if n.assessment.verdict == "INVOLVED"]
    for node in sorted(involved, key=lambda n: -n.remaining):
        amount = await _amount_to_freeze(work, trace, node)
        if amount < SMALLEST_FREEZE:
            continue
        lesson = work.fact("lessons", {}).get(node.account, {})
        plan = work.policy.plan(node.bank, min(amount, lesson.get("max_request", amount)), _evidence_kinds(work, node), set(lesson.get("refused", [])))
        if plan is None:
            work.note_once(node.account, "DECISION", f"No rule in force lets us freeze {node.account}", unsure=["We know of no usable bank rule"])
            continue
        missing = [*plan.missing, *(e for e in lesson.get("extra", []) if e not in _evidence_kinds(work, node) | {"ACCOUNT_CHECK"})]
        if "POLICE_REPORT" in plan.rule.needs_to_confirm(plan.amount) and plan.rule.kind == "TEMPORARY":
            await actions.ask(work, "POLICE_REPORT", f"{plan.rule.document} will need it to make {plan.amount:,} Tk permanent")
        if missing:
            await _get_missing(work, node, plan, missing)
            continue
        await _request_freeze(work, node, plan, lesson)


async def _amount_to_freeze(work: Work, trace: Trace, node: Node) -> int:
    """Only the stolen money that is still there, and never more than was stolen in all."""
    freezes = await work.freezes()
    requests = [a for a in await work.actions() if a.type == "REQUEST_FREEZE" and not a.key.startswith("renew:")]
    pending = [a for a in requests if a.status in WAITING]
    here = [a for a in requests if a.body["account_id"] == node.account]
    lesson = work.fact("lessons", {}).get(node.account, {})
    if any(a.status in WAITING for a in here) or lesson.get("blocked") or lesson.get("rejections", 0) >= 4:
        return 0
    if await _was_released(work, node.account):
        return 0
    held_here = sum(f.amount for f in actions.holding(freezes) if f.account_id == node.account)
    held_total = sum(f.amount for f in actions.holding(freezes)) + sum(a.body["amount"] for a in pending)
    amount = min(node.remaining - held_here, trace.stolen - held_total)
    if node.is_connected:
        frozen = sum(f["amount"] for f in node.record["freezes"] if f["status"] in {"ACTIVE", "STARTING", "UNDER_REVIEW"})
        amount = min(amount, node.record["balance"] - frozen)
    if amount >= SMALLEST_FREEZE and here and not any(rule.can_repeat for rule in work.policy.freeze_rules(node.bank)):
        work.note_once(node.account, "LIMIT", f"{node.bank} takes one freeze request for each account in a case, and we have used it")
        return 0
    return amount


async def _was_released(work: Work, account: str) -> bool:
    query = select(Freeze).where(Freeze.run_id == work.run.id, Freeze.account_id == account, Freeze.status == "RELEASED")
    return (await work.session.scalar(query.limit(1))) is not None


def _evidence_kinds(work: Work, node: Node) -> set[str]:
    kinds = {"TRACE", "ACCOUNT_CHECK"}
    if work.statement_ids():
        kinds.add("STATEMENT")
    if work.police_files():
        kinds.add("POLICE_REPORT")
    if work.fact("approvals", {}).get(node.account, {}).get("id"):
        kinds.add("APPROVAL")
    return kinds


async def _get_missing(work: Work, node: Node, plan: FreezePlan, missing: list[str]) -> None:
    rule = plan.rule
    if "POLICE_REPORT" in missing:
        await actions.ask(work, "POLICE_REPORT", f"{rule.document} needs it for {plan.amount:,} Tk")
    if "APPROVAL" in missing:
        await actions.start(
            work, f"approval:{node.account}",
            {"type": "ESCALATE", "account_id": node.account, "amount": plan.amount, "evidence": [*node.received, node.account]},
            f"Asked the duty manager to approve a freeze of {plan.amount:,} Tk in {node.account}, as {rule.document} requires",
        )
    needs = ", ".join(e.replace("_", " ").lower() for e in missing)
    work.note_once(node.account, "WAITING", f"The freeze in {node.account} waits for: {needs}", documents=[rule.document], rule=rule.quote)


async def _request_freeze(work: Work, node: Node, plan: FreezePlan, lesson: dict) -> None:
    rule, amount = plan.rule, plan.amount
    evidence = [*node.received]
    wanted = {*rule.needs(amount), *lesson.get("extra", [])}
    if "ACCOUNT_CHECK" in wanted:
        evidence.append(node.account)
    if "STATEMENT" in wanted:
        evidence += work.statement_ids()
    if "POLICE_REPORT" in wanted:
        evidence += work.police_files()
    if "APPROVAL" in wanted:
        approval = work.fact("approvals")[node.account]
        amount = min(amount, approval["amount"])
        evidence.append(approval["id"])

    body = {"type": "REQUEST_FREEZE", "account_id": node.account, "amount": amount, "basis": rule.document, "evidence": evidence}
    at_night = rule.channel(work.now) == "NIGHT"
    if at_night != lesson.get("flip_channel", False):
        body["channel"] = "NIGHT"
    attempt = sum(1 for a in await work.actions() if a.key.startswith(f"freeze:{node.account}:"))
    receipt = node.assessment.receipt()
    work.note(
        "DECISION", f"Freeze {amount:,} Tk in {node.account}", account=node.account, amount=amount,
        reason=f"Evidence reached {receipt['score']} of 100. We act from {receipt['freeze_at']}", **receipt,
        documents=[rule.document], rule=rule.quote, evidence=evidence, rejected_options=_rejected_options(work, node, rule, amount),
    )
    await actions.start(work, f"freeze:{node.account}:{attempt}", body, f"Asked {node.bank} to freeze {amount:,} Tk in {node.account}")


def _rejected_options(work: Work, node: Node, rule: FreezeRule, amount: int) -> list[str]:
    options = [f"Wait for more proof: {node.remaining:,} Tk is still there and can leave at any minute"]
    if node.is_connected and node.record["balance"] > amount:
        options.append(f"Freeze the whole balance: only {node.stolen_in:,} Tk of it came from this theft")
    for other in work.policy.freeze_rules(node.bank):
        if other.document != rule.document:
            lacking = [e for e in other.needs(amount) if e not in _evidence_kinds(work, node)]
            if lacking:
                options.append(f"Use {other.document}: it also needs {', '.join(lacking).replace('_', ' ').lower()}")
    return options


# 4. Make freezes last, or undo them


async def secure_freezes(work: Work) -> None:
    """Confirm temporary freezes, and freezes whose rule has changed."""
    for freeze in await work.freezes():
        under_review = freeze.status == "UNDER_REVIEW"
        if not under_review and not (freeze.status == "ACTIVE" and freeze.kind == "TEMPORARY"):
            continue
        new_document = work.fact("new_rule", {}).get(freeze.city_id)
        rule = work.policy.rule_for_document(freeze.bank, new_document or freeze.basis)
        if rule is None:
            continue
        needed = rule.needs_to_confirm(freeze.amount) if rule.kind == "TEMPORARY" else rule.needs(freeze.amount)
        if work.fact("confirm_needs_police", {}).get(freeze.city_id) and "POLICE_REPORT" not in needed:
            needed.append("POLICE_REPORT")
        evidence, missing = [e for e in freeze.evidence if e.startswith("TX-")], []
        for kind in needed:
            found = {
                "ACCOUNT_CHECK": [freeze.account_id], "STATEMENT": work.statement_ids(), "POLICE_REPORT": work.police_files(),
                "APPROVAL": [work.fact("approvals", {}).get(freeze.account_id, {}).get("id")],
            }.get(kind, evidence)
            if not found or found == [None]:
                missing.append(kind)
            elif kind != "TRACE":
                evidence += found
        if missing:
            await _wait_to_confirm(work, freeze, rule, missing)
            continue
        attempt = sum(1 for a in await work.actions() if a.key.startswith(f"confirm:{freeze.city_id}:{rule.document}:"))
        last = [a for a in await work.actions(*WAITING) if a.type == "CONFIRM_FREEZE" and a.body["freeze_id"] == freeze.city_id]
        if last or attempt >= 3:
            continue
        work.note(
            "DECISION", f"Confirm the freeze of {freeze.amount:,} Tk in {freeze.account_id}", documents=[rule.document], rule=rule.quote, evidence=evidence,
            reason="The bank changed its rule, so the freeze must meet the new one" if under_review else "A temporary freeze ends by itself unless we confirm it",
        )
        await actions.start(
            work, f"confirm:{freeze.city_id}:{rule.document}:{attempt}",
            {"type": "CONFIRM_FREEZE", "freeze_id": freeze.city_id, "basis": rule.document, "evidence": evidence},
            f"Asked {freeze.bank} to confirm the freeze in {freeze.account_id}",
        )


async def _wait_to_confirm(work: Work, freeze: Freeze, rule: FreezeRule, missing: list[str]) -> None:
    if "POLICE_REPORT" in missing:
        await actions.ask(work, "POLICE_REPORT", f"{rule.document} needs it to make {freeze.amount:,} Tk permanent")
    if "STATEMENT" in missing:
        await actions.ask(work, "HOW_IT_HAPPENED", f"{rule.document} needs the caller's statement")
    if "APPROVAL" in missing:
        await actions.start(
            work, f"approval:{freeze.account_id}",
            {"type": "ESCALATE", "account_id": freeze.account_id, "amount": freeze.amount, "evidence": [e for e in freeze.evidence if e.startswith("TX-")]},
            f"Asked for approval of the freeze in {freeze.account_id}",
        )
    if not freeze.expires_at or work.fact("asked", {}).get("POLICE_REPORT") in NO_REPORT:
        return
    ends, started = clock.parse(freeze.expires_at), clock.parse(freeze.started_at)
    renewing = [a for a in await work.actions(*WAITING) if a.key.startswith(f"renew:{freeze.city_id}:")]
    if not renewing and work.now >= started + RENEW_AFTER * (ends - started) and work.minutes_left > CLOSING_MARGIN + 6:
        await actions.start(
            work, f"renew:{freeze.city_id}:{freeze.started_at[11:16]}",
            {"type": "REQUEST_FREEZE", "account_id": freeze.account_id, "amount": freeze.amount, "basis": freeze.basis, "evidence": freeze.evidence},
            f"Renew the temporary freeze in {freeze.account_id} early, while we wait for: {', '.join(missing).replace('_', ' ').lower()}",
        )


async def _undo_wrong_freezes(work: Work, trace: Trace) -> None:
    """The second look: new evidence can show that we froze an innocent person's money."""
    for freeze in actions.holding(await work.freezes()):
        node = trace.nodes.get(freeze.account_id)
        if node is None or not node.assessment.is_innocent:
            continue
        reason = "; ".join(s.reason for s in node.assessment.signals if s.points < 0)
        evidence = [*node.received, node.account, *work.statement_ids()]
        work.note_once(
            freeze.city_id, "DECISION", f"Lift our freeze in {freeze.account_id}: new evidence shows it was wrong", reason=reason,
            documents=[work.policy.release_rule(freeze.bank).document], evidence=evidence, **node.assessment.receipt(),
        )
        await actions.start(
            work, f"release:{freeze.city_id}",
            {"type": "RELEASE_FREEZE", "freeze_id": freeze.city_id, "reason": reason, "evidence": evidence},
            f"Asked {freeze.bank} to lift the freeze in {freeze.account_id}",
        )


# 5. Finish


async def _close_if_finished(work: Work, trace: Trace) -> None:
    freezes = actions.holding(await work.freezes())
    frozen = sum(f.amount for f in freezes if f.kind == "PERMANENT" and f.status != "UNDER_REVIEW")
    out_of_time = work.minutes_left <= CLOSING_MARGIN
    if not out_of_time:
        busy = [a for a in await work.actions(*WAITING) if a.type not in {"WATCH_ACCOUNT", "LIST_REQUESTS"}]
        police = work.fact("asked", {}).get("POLICE_REPORT")
        unfinished = [f for f in freezes if (f.kind == "TEMPORARY" and police not in NO_REPORT) or f.status == "UNDER_REVIEW"]
        waits_for_report = police == "LATER" and any(
            n.assessment.verdict == "INVOLVED" and n.remaining >= SMALLEST_FREEZE and n.bank in {f.bank for f in await work.freezes() if f.kind == "TEMPORARY"}
            for n in trace.nodes.values()
        )
        all_settled = frozen + trace.cashed_out >= trace.stolen - SMALLEST_FREEZE
        in_doubt = any(n.assessment.verdict == "UNSURE" and n.remaining >= SMALLEST_FREEZE for n in trace.nodes.values())
        if busy or unfinished or waits_for_report or (not all_settled and work.minutes_open < (UNSURE_MINUTES if in_doubt else SETTLE_MINUTES)):
            return

    verdicts = {n.assessment.verdict for n in trace.nodes.values()}
    evidence = [*{p["ref"]: None for p in work.fact("stolen")}, *work.statement_ids(), *trace.nodes]
    if frozen >= trace.stolen - SMALLEST_FREEZE:
        outcome, text = "RECOVERED", "recovered"
    elif frozen:
        outcome, text = "PARTIAL", "partial"
    elif "INVOLVED" in verdicts:
        outcome, text = "LOST", "lost"
    else:
        outcome, text = "REJECTED", "unproven" if "UNSURE" in verdicts else "rejected"
    await _close(work, outcome, text, _report(work, trace, freezes, frozen), evidence, stolen=trace.stolen, frozen=frozen)


def _report(work: Work, trace: Trace, freezes: list[Freeze], frozen: int) -> str:
    lines = [f"Reported theft: {trace.stolen:,} Tk. Permanently frozen: {frozen:,} Tk. Taken out as cash: {trace.cashed_out:,} Tk."]
    for freeze in freezes:
        lines.append(f"{freeze.kind.title()} freeze {freeze.city_id}: {freeze.amount:,} Tk in {freeze.account_id} under {freeze.basis}.")
    for node in trace.nodes.values():
        main = max(node.assessment.signals, key=lambda s: abs(s.points), default=None)
        if main:
            lines.append(f"{node.account}: {node.assessment.verdict.lower()} ({node.assessment.score}/100). Main reason: {main.reason}.")
    unsure = {u for node in trace.nodes.values() for u in node.assessment.unsure}
    if unsure:
        lines.append("Unsure: " + "; ".join(sorted(unsure)) + ".")
    return "\n".join(lines)


async def _close(work: Work, outcome: str, text: str, report: str, evidence: list[str], **amounts: int) -> None:
    messages = await work.messages()
    first = messages[0]
    language = (first.reading or {}).get("language", "en")
    someone_else = (first.reading or {}).get("about_someone_else", False)
    if not work.fact("owner_writes", not someone_else) and text != "duplicate":
        text = "other_owner"
    if text in {"recovered", "partial", "lost"}:
        to_caller = say(text, language, **amounts)
    else:
        to_caller = say(text, language)
    await close_case(work, outcome, to_caller, report, evidence)


async def close_case(work: Work, outcome: str, to_caller: str, report: str, evidence: list[str]) -> None:
    await work.save()
    await work.city.close_case(
        work.case.city_id,
        {"outcome": outcome, "message_to_caller": to_caller, "report_to_bank": report, "evidence": list(dict.fromkeys(evidence))},
    )
    case = work.case
    case.status, case.outcome = "CLOSED", outcome
    case.closed_at = work.now.isoformat(timespec="seconds")
    case.message_to_caller, case.report_to_bank = to_caller, report
    work.note("CLOSED", f"Closed as {outcome.replace('_', ' ').lower()}", message_to_caller=to_caller, report_to_bank=report, evidence=evidence)
    await work.save()
