"""Receives events, keeps them, and moves every case forward on time.

An event is saved before we answer 200, and marked as processed only when its
work is done. After a crash the unfinished ones simply run again, and the
city's inbox fills in whatever we missed while we were away.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Awaitable

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .cases import actions, release, theft
from .cases.desk import Desk
from .cases.recorder import record
from .cases.statements import answer_arrived
from .cases.work import Services, Work
from .city import clock
from .city.client import CityClient, CityError
from .policy.change import read_rule_change
from .storage.models import Action, Case, Event, Freeze, Message, Run, utc_now

log = logging.getLogger(__name__)

CATCH_UP_SECONDS = 20
LONGEST_RETRY_SECONDS = 30
REVISIT_CITY_MINUTES = 1.5  # look at every open case at least this often


class Engine:
    def __init__(self, services: Services, city_url: str):
        self._services, self._city_url = services, city_url
        self._workers: dict[int, RunWorker] = {}
        self._receiving = asyncio.Lock()

    async def start(self) -> None:
        """Pick up every run that was going when we stopped."""
        async with self._services.database.session() as session:
            runs = await session.scalars(select(Run).where(Run.status != "ENDED", Run.city_url == self._city_url))
            for run in runs:
                self._work_on(run.id, run.city_run_id, resumed=True)

    async def stop(self) -> None:
        await asyncio.gather(*(worker.stop() for worker in self._workers.values()))

    async def receive(self, event: dict) -> bool:
        """Save an event. Returns False if we already had it."""
        async with self._receiving, self._services.database.session() as session:
            run = await self._run_of(session, event)
            saved = await save_event(session, run.id, event)
            await session.commit()
        self._work_on(run.id, run.city_run_id).wake()
        return saved

    async def _run_of(self, session: AsyncSession, event: dict) -> Run:
        query = select(Run).where(Run.city_url == self._city_url, Run.city_run_id == event["run_id"]).order_by(Run.id.desc())
        run = await session.scalar(query.limit(1))
        if run and event["kind"] == "BANK_JOINED" and self._is_new_run(run, event):
            run.status = "ENDED"  # a new container counts from R-1 again
            if old := self._workers.pop(run.id, None):
                await old.stop()
            run = None
        if run is None:
            run = Run(city_url=self._city_url, city_run_id=event["run_id"], clock_city=event["at"], clock_real=time.time(), last_seen=time.time())
            session.add(run)
            await session.flush()
        return run

    @staticmethod
    def _is_new_run(run: Run, event: dict) -> bool:
        """Tokens belong to one run only, so a different token means a different run."""
        known = run.banks.get(event["bank"])
        return known["token"] != event["token"] if known else run.status != "JOINING"

    def _work_on(self, run_id: int, city_run_id: str, resumed: bool = False) -> "RunWorker":
        if run_id not in self._workers:
            self._workers[run_id] = RunWorker(self._services, run_id, city_run_id, resumed)
        return self._workers[run_id]


async def save_event(session: AsyncSession, run_id: int, event: dict) -> bool:
    try:
        async with session.begin_nested():
            session.add(Event(run_id=run_id, n=event["n"], kind=event["kind"], payload=event))
        return True
    except IntegrityError:
        return False


class RunWorker:
    """Everything that happens in one run."""

    def __init__(self, services: Services, run_id: int, city_run_id: str, resumed: bool):
        self._services, self._run_id, self._resumed = services, run_id, resumed
        self._city = CityClient(services.http, city_run_id)
        self._desk = Desk(services, run_id, self._city)
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._working: dict[str, asyncio.Task] = {}
        self._visited: dict[int, float] = {}
        self._dirty: set[int] = set()
        self._failures: dict[int, tuple[int, float]] = {}  # event id: times failed, when to try again
        self._wake = asyncio.Event()
        self._task = asyncio.create_task(self._loop())

    def wake(self) -> None:
        self._wake.set()

    async def stop(self) -> None:
        tasks = [self._task, *self._working.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # The loop

    async def _loop(self) -> None:
        caught_up_at = 0.0
        if self._resumed:
            await self._guard(self._recover())
        while True:
            self._wake.clear()
            if time.monotonic() - caught_up_at > CATCH_UP_SECONDS:
                caught_up_at = time.monotonic()
                await self._guard(self._catch_up())
            running = await self._guard(self._take_events())
            if running is False:
                return
            await self._guard(self._visit_cases())
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1)
            except TimeoutError:
                pass

    async def _guard(self, work: Awaitable):
        """One failure must never stop the run."""
        try:
            return await work
        except CityError as error:
            log.warning("Run %s: %s", self._run_id, error)
        except Exception:
            log.exception("Run %s: a step failed and will be tried again", self._run_id)

    def _spawn(self, name: str, work: Awaitable) -> None:
        task = asyncio.create_task(self._guard(work), name=name)
        self._working[name] = task
        task.add_done_callback(lambda _: (self._working.pop(name, None), self.wake()))

    async def _recover(self) -> None:
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            away = time.time() - (run.last_seen or time.time())
            state = await self._city.run()
            clock.set_clock(run, state["at"])
            missed = await self._fetch_missed(session)
            cases = await session.scalar(select(func.count(Case.id)).where(Case.run_id == run.id, Case.status != "CLOSED"))
            record(
                session, run, "RECOVERY", f"Back after {away:.0f} seconds away. Caught up on {missed} missed events and resumed {cases} open cases",
                seconds_away=round(away), missed_events=missed, open_cases=cases,
            )
            await session.commit()

    async def _catch_up(self) -> None:
        async with self._services.database.session() as session:
            await self._fetch_missed(session)
            await session.commit()

    async def _fetch_missed(self, session: AsyncSession) -> int:
        """Ask for everything after the last event before the first gap."""
        have = list(await session.scalars(select(Event.n).where(Event.run_id == self._run_id).order_by(Event.n)))
        last = have[0] - 1 if have and have[0] <= 1 else 0
        for n in have:
            if n != last + 1:
                break
            last = n
        events = await self._city.inbox(last)
        return sum([await save_event(session, self._run_id, event) for event in events if event["n"] not in have])

    async def _take_events(self) -> bool:
        """Start work on new events, in order. Returns False when the run is over."""
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            run.last_seen = time.time()
            query = select(Event).where(Event.run_id == self._run_id, Event.processed_at.is_(None)).order_by(Event.n)
            events = list(await session.scalars(query))
            await session.commit()
        for event in events:
            name = f"event-{event.id}"
            if name in self._working or time.monotonic() < self._failures.get(event.id, (0, 0))[1]:
                continue
            if event.kind in {"MESSAGE", "ACTION_RESULT", "CALLER_UPDATE", "TRANSFER_SEEN"}:
                self._spawn(name, self._process(event))
            else:
                await self._guard(self._process(event))
        return run.status != "ENDED" and not any(e.kind == "RUN_ENDED" for e in events)

    async def _process(self, event: Event) -> None:
        handler = getattr(self, f"_on_{event.kind.lower()}", None)
        try:
            if handler:
                await handler(event.payload)
        except Exception:
            times = self._failures.get(event.id, (0, 0))[0] + 1
            self._failures[event.id] = times, time.monotonic() + min(2 ** (times - 1), LONGEST_RETRY_SECONDS)
            raise
        async with self._services.database.session() as session:
            saved = await session.get_one(Event, event.id)
            saved.processed_at = utc_now()
            await session.commit()

    # Events

    async def _on_bank_joined(self, event: dict) -> None:
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            run.banks[event["bank"]] = {"token": event["token"], "connected": False}
            await session.commit()
            await self._city.connect_bank(event["bank"], event["token"])
            run.banks[event["bank"]] = {"token": event["token"], "connected": True}
            record(session, run, "CONNECTED", f"{event['name']} connected")
            await session.commit()

    async def _on_run_started(self, event: dict) -> None:
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            run.status, run.ends_at = "RUNNING", event["ends_at"]
            run.seconds_per_minute = event["seconds_per_minute"]
            clock.set_clock(run, event["at"])
            record(session, run, "STARTED", "All banks are connected and the clock is running")
            await session.commit()

    async def _on_message(self, event: dict) -> None:
        async with self._services.database.session() as session:
            message = await session.scalar(select(Message).where(Message.run_id == self._run_id, Message.city_id == event["id"]))
            if message is None:
                message = Message(
                    run_id=self._run_id, city_id=event["id"], at=event["at"], bank=event["bank"], customer=event["customer"],
                    text=event["text"], transfer_ref=event["transfer_ref"], attachments=event["attachments"],
                )
                session.add(message)
                await session.commit()
            message_id = message.id
        if case_id := await self._desk.handle(message_id):
            self._dirty.add(case_id)

    async def _on_action_result(self, event: dict) -> None:
        async with self._services.database.session() as session:
            query = select(Action).where(Action.run_id == self._run_id, Action.city_id == event["action_id"])
            action = await session.scalar(query)
        if action is None:
            return  # its request timed out. actions.py finds the result in the city's records
        async with self._locks[action.case_id], self._services.database.session() as session:
            work = await self._open(session, action.case_id)
            action = await session.get_one(Action, action.id)
            await actions.apply_result(work, action, event["result"])
        self._dirty.add(action.case_id)

    async def _on_caller_update(self, event: dict) -> None:
        async with self._services.database.session() as session:
            message = await session.scalar(select(Message).where(Message.run_id == self._run_id, Message.city_id == event["message_id"]))
        if message is None or message.case_id is None:
            return
        async with self._locks[message.case_id], self._services.database.session() as session:
            work = await self._open(session, message.case_id)
            await answer_arrived(work, event["info"], "AVAILABLE", event)
            await work.save()
        self._dirty.add(message.case_id)

    async def _on_transfer_seen(self, event: dict) -> None:
        async with self._services.database.session() as session:
            query = select(Action).where(Action.run_id == self._run_id, Action.city_id == event["action_id"])
            watch = await session.scalar(query)
            if watch is None:
                return
            run, transfer = await session.get_one(Run, self._run_id), event["transfer"]
            way = "left" if transfer["dir"] == "OUT" else "reached"
            record(session, run, "SEEN", f"{transfer['amount']:,} Tk {way} {event['account_id']}", case_id=watch.case_id, evidence=[transfer["ref"]])
            await session.commit()
        self._dirty.add(watch.case_id)

    async def _on_freeze_lapsed(self, event: dict) -> None:
        async with self._services.database.session() as session:
            freeze = await session.scalar(select(Freeze).where(Freeze.run_id == self._run_id, Freeze.city_id == event["freeze_id"]))
            if freeze is None:
                return
            freeze.status = "LAPSED"
            run = await session.get_one(Run, self._run_id)
            record(session, run, "LAPSED", f"The temporary freeze of {event['amount']:,} Tk in {event['account_id']} ended", case_id=freeze.case_id)
            await session.commit()
        self._dirty.add(freeze.case_id)

    async def _on_rule_change(self, event: dict) -> None:
        document = event["document"]
        pdf = await self._city.file(document["attachment"]["url"]) if document["attachment"] else None
        change = await read_rule_change(self._services.llm, self._run_id, event, document["body"], pdf)
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            if not any(c["document"] == change["document"] for c in run.policy_changes):
                run.policy_changes.append(change)
                record(session, run, "RULE_CHANGE", f"{event['bank']} replaced {event['withdrawn']} with {document['id']}: {change['summary']}", documents=[document["id"]])
            reviewed = await session.scalars(select(Freeze).where(Freeze.run_id == self._run_id, Freeze.city_id.in_(event["freezes_under_review"])))
            for freeze in reviewed:
                freeze.status = "UNDER_REVIEW"
                case = await session.get_one(Case, freeze.case_id)
                case.facts["new_rule"] = {**case.facts.get("new_rule", {}), freeze.city_id: change["freeze"][0]["document"] if change["freeze"] else document["id"]}
                record(session, run, "RULE_CHANGE", f"Freeze {freeze.city_id} must meet {document['id']} now", case_id=case.id, documents=[document["id"]])
                self._dirty.add(case.id)
            await session.commit()

    async def _on_run_ended(self, event: dict) -> None:
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            clock.set_clock(run, event["at"])
            for case in await session.scalars(select(Case).where(Case.run_id == run.id, Case.status != "CLOSED")):
                case.status = "UNFINISHED"
                record(session, run, "ENDED", "The run ended before this case was closed", case_id=case.id)
            record(session, run, "ENDED", "The run is over. All records are kept")
            run.status = "ENDED"
            await session.commit()

    # Cases

    async def _visit_cases(self) -> None:
        async with self._services.database.session() as session:
            run = await session.get_one(Run, self._run_id)
            if run.status != "RUNNING":
                return
            reviewing = select(Freeze.case_id).where(Freeze.run_id == run.id, Freeze.status == "UNDER_REVIEW")
            query = select(Case.id).where(Case.run_id == run.id, or_(Case.status == "INVESTIGATING", Case.id.in_(reviewing)))
            case_ids = list(await session.scalars(query))
        every = REVISIT_CITY_MINUTES * run.seconds_per_minute
        for case_id in case_ids:
            name, due = f"case-{case_id}", time.monotonic() - self._visited.get(case_id, -1e9) >= every
            if name not in self._working and (due or case_id in self._dirty):
                self._dirty.discard(case_id)
                self._visited[case_id] = time.monotonic()
                self._spawn(name, self._advance(case_id))

    async def _advance(self, case_id: int) -> None:
        async with self._locks[case_id], self._services.database.session() as session:
            work = await self._open(session, case_id)
            await actions.continue_unfinished(work)
            if work.case.status == "CLOSED":
                await theft.secure_freezes(work)
            elif work.case.kind == "THEFT":
                await theft.advance(work)
            else:
                await release.advance(work)
            await work.save()

    async def _open(self, session: AsyncSession, case_id: int) -> Work:
        run = await session.get_one(Run, self._run_id)
        return Work(self._services, session, run, self._city, await session.get_one(Case, case_id))
