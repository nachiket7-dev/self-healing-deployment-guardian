"""One real release, from the first look at the two places to what becomes of the new version.

The guardian deploys it beside the version that is serving, sends both the same test requests, and lets the same
`Guardian` as everywhere else judge the one that visitors get. It switches back without asking, and calls that a success
only after the old version was checked. If the new one stays good, a person says whether to keep it."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from statistics import median

import httpx

from ..domain.guardian import Decision, Guardian
from ..domain.policy import (
    PolicyConfig,
    ReleaseConfig,
    Window,
    compute_baseline,
    error_limit,
    latency_limit,
    p95,
)
from ..domain.router import RELEASE_VERSION, STABLE_VERSION
from ..domain.routes import Routes, Sample, Samples, route_baselines
from ..domain.state_machine import State
from .catalog import App, Call
from .crash import last_words
from .places import Closed, Places
from .record import Answer, Check, Early, Entry, Person, Question, Record, Suggestion, clean
from .slots import FINISHED, HostError, Slots
from .store import Memory, Saved, Store, StoreError

ROLES = (STABLE_VERSION, RELEASE_VERSION)
now = time.monotonic


class Stopped(Exception):
    """The release cannot go on. The text says why, for the person who started it."""


class Refused(Exception):
    """What was asked for is not possible now. The text says why."""


class Releases:
    """Runs one release at a time, and remembers the last ones."""

    def __init__(
        self,
        app: App,
        slots: Slots,
        web: httpx.AsyncClient,
        cfg: PolicyConfig | None = None,
        steps: ReleaseConfig | None = None,
        explain: Callable[[Record], Awaitable[None]] | None = None,
        store: Store | None = None,
    ):
        self.app, self.web, self.explain = app, web, explain
        self.cfg, self.steps = replace(cfg or PolicyConfig(), **app.limits), steps or ReleaseConfig()
        self._refuse_an_app_with_too_few_requests()
        self.places = Places(slots, web, app.first, self.cfg.request_timeout_ms / 1000)
        self.store = store or Memory()
        self.all: list[Record] = []  # the newest first
        self.ready = False  # the past has been read, so it is known which version people kept
        self._unread: str | None = None  # why the past is missing
        self._unsaved: str | None = None  # why the present may be missing after the next restart
        self._to_write: dict[int, Record] = {}
        self._writing = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()
        self._closing = False

    def _refuse_an_app_with_too_few_requests(self) -> None:
        """Its checks, or one of its routes, would always be "too few to judge", and that is not the same as good."""
        cfg, app = self.cfg, self.app
        if len(app.calls) < cfg.min_requests:
            raise ValueError(
                f"{app.name} lists {len(app.calls)} requests, and a check needs {cfg.min_requests}."
            )
        for r in app.requests:
            if r["count"] * cfg.route_windows < cfg.min_requests:
                need = -(-cfg.min_requests // cfg.route_windows)
                raise ValueError(
                    f"{app.name} asks for {r['route']} {r['count']} times in a check, and it needs {need}."
                )

    # -- what the server calls -------------------------------------------------------------------------------------
    @property
    def last(self) -> Record | None:
        return self.all[0] if self.all else None

    @property
    def busy(self) -> bool:
        return self.last is not None and self.last.phase != "ended"

    @property
    def serving(self) -> str:
        return self.places.serving

    @property
    def trouble(self) -> str | None:
        """With the database, in words for the page."""
        return self._unsaved or self._unread

    @property
    def left(self) -> int:
        """How many releases may still begin today. The owner's count too, because they use the same free hours."""
        since = datetime.now(UTC) - timedelta(days=1)
        return max(0, self.steps.releases_a_day - sum(r.started > since for r in self.all))

    @property
    def next_at(self) -> datetime | None:
        """When there is room again, if today's releases are used up."""
        if self.left:
            return None
        return self.all[self.steps.releases_a_day - 1].started + timedelta(days=1)

    def plan(self, version: str) -> list[str]:
        """What will happen, before anyone agrees to it. The numbers are the ones the rules use."""
        cfg, old = self.cfg, self.serving
        routes, each = len(self.app.requests), len(self.app.calls)
        watched = self.steps.watch_windows * cfg.window_seconds
        learning = cfg.baseline_windows * cfg.window_seconds
        return [
            f"I start {version} beside {old}, try each of the {routes} kinds of test request on it once, and measure "
            f"{old} for {learning:g} seconds to learn what normal looks like. Visitors stay on {old}.",
            f"Then visitors get {version}. For {watched / 60:g} minutes I send both versions the same {each} test "
            f"requests every {cfg.window_seconds:g} seconds and compare them.",
            f"A check is bad if too many requests fail or take too long, on the whole or for one kind of request. After "
            f"{cfg.breach_windows} bad checks in a row, or {cfg.flap_breaches} of the last {cfg.flap_span}, "
            f"I send everyone back to {old} without asking, and check that {old} is well.",
            f"If {version} stays good, I ask you whether to keep it. If nobody answers within "
            f"{_minutes(self.steps.decide_windows * cfg.window_seconds)}, visitors go back to {old}.",
        ]

    def start(self, version: str, by: Person = "visitor", after: Record | None = None) -> Record:
        """`after` is the release whose suggestion somebody is saying yes to."""
        if not self.ready:
            raise Refused("I am still reading which releases there were. Try again in a few seconds.")
        if self.busy:
            raise Refused(f"Release {self.last.version} is still going. Wait for it to end.")
        if version == self.serving:
            raise Refused(f"Visitors already get {version}.")
        r, why = Record(self.app, version, self.serving, self.cfg.window_seconds), ""
        if after:
            r.after = {"id": after.id, "version": after.version, "outcome": after.outcome}
            why = f"A yes to the suggestion after release {after.version}."
        elif self.last:
            self._close_suggestion(self.last)
        self.all = [r, *self.all][: self.steps.history]
        r.say("you", f"Started release {version}, {r.title[0].lower()}{r.title[1:]}.", kind="started")
        r.decide(by, f"Release {version}", why)
        self.save(r)
        self.spawn(self._run(r))
        return r

    def decide(self, number: int, question: int, keep: bool, by: Person = "visitor") -> Record:
        """The answer to "keep it, or not?". It counts once, and only while nothing has changed since the question."""
        r = self.last
        if r is None or r.id != number or r.question is None or r.question.id != question:
            raise Refused("That question is no longer open. Something changed since it was asked.")
        if r.question.keep is not None:
            raise Refused("That question was already answered.")
        r.question.keep = keep
        answer = f"Keep {r.version}" if keep else f"Go back to {r.old}"
        r.say("you", f"{answer}.", kind="decided")
        r.decide(by, answer)
        return r

    def suggested(self, number: int, suggestion: int) -> tuple[Record, Suggestion]:
        """The suggestion with this number, if it can still be answered."""
        r = next((r for r in self.all if r.id == number), None)
        if r is None or r.suggestion is None or r.suggestion.id != suggestion:
            raise Refused("There is no such suggestion.")
        if r.suggestion.answer in ("yes", "no"):
            raise Refused("That suggestion was already answered.")
        if r.suggestion.answer or r is not self.last:
            raise Refused(
                "That suggestion does not count any more. Another release was started since, or I was restarted."
            )
        return r, r.suggestion

    def answer(self, number: int, suggestion: int, yes: bool, by: Person = "visitor") -> Record:
        """A yes or no to what was suggested. It counts once. A yes starts the one release that was suggested, and
        nothing else. Returns that one, or after a no the one that it was said to."""
        r, s = self.suggested(number, suggestion)
        # If the start is refused, nothing was answered yet. Nothing is waited for in between, so no second yes fits in.
        then = self.start(s.version, by, after=r) if yes else r
        s.answer, s.led_to = ("yes", then.id) if yes else ("no", None)
        whose = "the AI" if s.who == "helper" else "a fixed rule"
        agreed = yes == (s.advice == "release")
        r.say("you", f"Yes, {s.step}." if yes else f"No, stay on {r.old}.", kind="decided")
        r.decide(
            by,
            f"{s.step[0].upper()}{s.step[1:]}" if yes else f"Stay on {r.old}",
            f"As {whose} suggested." if agreed else f"Against what {whose} suggested.",
        )
        self.save(r)
        return then

    def _close_suggestion(self, r: Record) -> None:
        """It was made before the release that begins now, and that one may change what it was based on."""
        if r.suggestion and r.suggestion.answer is None:
            r.suggestion.answer = "expired"
            self.save(r)

    def spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)  # a task that nothing holds on to can vanish half-way
        task.add_done_callback(self._tasks.discard)

    # -- remembering -----------------------------------------------------------------------------------------------
    async def load(self) -> None:
        """Read what was saved before this start. A release that had not ended by then was cut off."""
        try:
            for _ in range(self.steps.load_tries):
                try:
                    found = await self.store.load(self.app.key, self.steps.history)
                except StoreError as err:
                    self._unread = f"{err} Releases from before the last restart are missing here."
                    await self._pause()
                else:
                    self._unread = None
                    return self._recall(found)
        finally:
            self.ready = True

    def _recall(self, found: list[Saved]) -> None:
        kept = False
        for saved in found:
            try:
                r = Record.from_past(self.app, saved.shown)
            except (KeyError, TypeError, ValueError):  # saved by an older guardian that did it differently
                continue
            r.slot = saved.slot
            if r.outcome == "kept" and not kept and r.version in self.app.versions:
                kept, self.places.serving = True, r.version
                if r.slot != self.places.slot[STABLE_VERSION]:
                    self.places.trade()
            if r.phase != "ended":
                self._cut_off(r)
                self.save(r)
            self.all.append(r)
        del self.all[self.steps.history :]  # the last one that was kept can be older than these

    def save(self, r: Record) -> None:
        """In the background, because no release waits for a database."""
        self._to_write[r.id] = r
        if not self._closing:
            self.spawn(self._write())

    async def _write(self) -> None:
        """One at a time, and each as it is at that moment, so an older state cannot win. What could not be written
        stays on the list for the next time."""
        async with self._writing:
            while self._to_write:
                number, r = self._to_write.popitem()  # first, because it may change again while it is written
                written = False
                try:
                    await self.store.save(self.app.key, Saved(number, r.outcome, r.slot, r.shown()))
                    written, self._unsaved = True, None
                except StoreError as err:
                    self._unsaved = f"{err} The last release may be missing here after a restart."
                    return
                finally:
                    if not written:
                        self._to_write.setdefault(number, r)

    async def close(self) -> None:
        self._closing = True
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self._write()

    async def _pause(self) -> None:
        """Before asking somebody else's server the same thing again."""
        await asyncio.sleep(min(1.0, self.cfg.window_seconds / 5))

    def _cut_off(self, r: Record) -> None:
        """The guardian stopped in the middle of it. What was not seen to the end is not called a success."""
        where = _where_visitors_are(r)
        r.serving, r.question, r.phase = STABLE_VERSION, None, "ended"
        text = "I was restarted before I had said everything about this release."
        if r.outcome is None:
            r.outcome = "interrupted"
            r.decide("guardian", "End the release without a result", "I was restarted in the middle of it.")
            text = (
                f"I was restarted in the middle of this release, so it has no result. Whether {r.version} is good is "
                f"not known. {where}"
            )
        for entry in r.thread:
            entry.pending = False
        r.say("guardian", text, kind="bad")

    # -- the release -----------------------------------------------------------------------------------------------
    async def _run(self, r: Record) -> None:
        try:
            await self._prepare(r)
            if await self._deploy_new(r):
                await self._watch(r, *await self._learn(r))
            if self.explain and r.outcome in ("taken_back", "needs_person", "never_served", "good"):
                self._enter(r, "explaining")
                await self.explain(r)
                if r.suggestion:
                    r.suggestion.plan = self.plan(r.suggestion.version)
        except asyncio.CancelledError:
            self._cut_off(r)
            raise
        except (Stopped, HostError) as err:
            self._give_up(r, str(err))
        except Exception as err:  # it must end with a reason, never in silence
            self._give_up(r, f"Something broke in the guardian itself ({type(err).__name__}).")
            raise
        finally:
            self._send_visitors(r, STABLE_VERSION)
            r.question = None
            for entry in r.thread:
                entry.pending = False
            self._enter(r, "ended")

    def _enter(self, r: Record, phase: str) -> None:
        r.phase = phase
        self.save(r)

    def _give_up(self, r: Record, why: str) -> None:
        self._send_visitors(r, STABLE_VERSION)
        if r.outcome is None:
            r.outcome = "stopped"
            text = f"{why} The release ends here, without a result. {_where_visitors_are(r)}"
            r.say("guardian", text, kind="bad")
            r.decide("guardian", "End the release without a result", why)

    def _send_visitors(self, r: Record, role: str) -> None:
        if self.places.router.active != role:
            self.places.router.switch(role)
            r.serving = role

    # -- deploying -------------------------------------------------------------------------------------------------
    async def _prepare(self, r: Record) -> None:
        """Wake both places, and make sure that the version visitors should get is really there."""
        t, places = now(), self.places
        note = r.say("guardian", "Looking whether both places for the app are awake.", pending=True)
        there = await places.wake(self.steps.wake_timeout_s)
        waited = now() - t
        if None in there.values():
            r.finish(note, "One of the two places for the app does not answer.")
        elif waited > 5:
            r.finish(
                note, f"Both places for the app were asleep or slow. They answered after {waited:.0f} s."
            )
        else:
            r.finish(note, "Both places for the app are awake.")
        if there[places.slot[STABLE_VERSION]] == r.old:
            return
        if there[places.slot[RELEASE_VERSION]] == r.old:
            places.trade()  # it runs in the other place
            return
        note = r.say("guardian", f"{r.old} is not in its place, so I put it back first.", pending=True)
        r.decide("guardian", f"Put {r.old} back in its place", "It was not running there.")
        took = await self._deploy(r.old, STABLE_VERSION)
        r.finish(note, f"{r.old} was not in its place, so I put it back first. That took {took:.0f} s.")

    async def _deploy(self, version: str, role: str) -> float:
        """Start a version in a place and wait until it is the one that answers there."""
        slot, slots, t = self.places.slot[role], self.places.slots, now()
        deploy_id, status, streak = await slots.deploy(slot, version), "", 0
        while now() - t < self.steps.deploy_timeout_s:
            streak = streak + 1 if await self.places.version_in(slot) == version else 0
            if status not in FINISHED:
                with suppress(HostError):  # an answer that got lost ends nothing, there is time to ask again
                    status = await slots.status(slot, deploy_id)
            if status == "live" and streak >= self.steps.live_answers:
                return now() - t
            if status in FINISHED - {"live"}:
                raise Stopped(f"{version} did not start. Render calls it “{status.replace('_', ' ')}”.")
            await self._pause()
        if status not in FINISHED:
            await slots.cancel(slot, deploy_id)
        raise Stopped(f"{version} was not up after {self.steps.deploy_timeout_s:.0f} s, so I gave up.")

    async def _deploy_new(self, r: Record) -> bool:
        """Get the new version up and tried once. If that fails, no visitor was ever sent to it."""
        self._enter(r, "deploying")
        old, new, since = r.old, r.version, datetime.now(UTC)
        note = r.say("guardian", f"Render is starting {new}. Visitors stay on {old}.", pending=True)
        try:
            took = await self._deploy(new, RELEASE_VERSION)
        except Stopped as err:
            r.outcome = "never_served"
            r.finish(note, f"{err} No visitor was ever sent to it.", kind="bad")
            r.decide("guardian", f"Send nobody to {new}", str(err))
            await self._read_last_words(r, since)
            return False
        r.finish(
            note, f"{new} is up after {took:.0f} s, and says that it is {new}. Visitors are still on {old}."
        )
        return await self._first_try(r)

    async def _read_last_words(self, r: Record, since: datetime) -> None:
        note = r.say("guardian", f"Reading what {r.version} printed before it stopped.", pending=True)
        slot, files, t, why = self.places.slot[RELEASE_VERSION], self.app.files(r.version), now(), None
        while why is None and now() - t < self.steps.log_timeout_s:
            with suppress(HostError):  # an answer that got lost ends nothing here either
                why = last_words(await self.places.slots.printed(slot, since), files)
            if why is None:
                await self._pause()
        if why is None:
            r.finish(note, f"Render shows nothing that {r.version} printed about it.")
            return
        r.early.append(Early(RELEASE_VERSION, why, "printed while it was starting"))
        r.finish(note, f"The last thing it printed was: {why}", facts=["l1"])

    async def _first_try(self, r: Record) -> bool:
        """Each kind of request once, to both versions: a request that fails on both says nothing about the new one."""
        calls, failed = self.app.first_try(), []
        for call in calls:
            mine, theirs = await asyncio.gather(*(self._ask(call, role) for role in reversed(ROLES)))
            if not mine.ok:
                failed.append(mine)
            r.early += [
                Early(a.role, a.note, f"at the first try of {a.route}") for a in (mine, theirs) if not a.ok
            ]
        if not failed:
            r.early.clear()  # the old version alone had trouble, and the watch will show whether that goes on
            r.say(
                "guardian",
                f"First try passed: {r.version} answered each of the {len(calls)} kinds of test request.",
            )
            return True
        r.outcome = "never_served"
        text = f"{r.version} failed its first try. {failed[0].route} gave: {failed[0].note}. No visitor was ever sent to it."
        if also := [e for e in r.early if e.role == STABLE_VERSION]:
            text += f" {r.old} had trouble too: {also[0].note}."
        r.say("guardian", text, kind="bad", facts=[f"l{i + 1}" for i in range(len(r.early))])
        r.decide("guardian", f"Send nobody to {r.version}", "It failed its first try.")
        return False

    # -- measuring -------------------------------------------------------------------------------------------------
    async def _ask(self, call: Call, role: str) -> Answer:
        """One test request, straight to one version. These requests are known to be good, so a 404 is a failure too."""
        t, note, ok = now(), "", False
        try:
            async with asyncio.timeout(self.cfg.request_timeout_ms / 1000):
                res = await self.web.request(call.method, self.places.url(role) + call.path)
            ok = res.status_code < 400
            if not ok:
                note = clean(f"{res.status_code} {res.text if len(res.text) < 500 else ''}")
        except TimeoutError:
            note = f"no answer within {self.cfg.request_timeout_ms / 1000:g} s"
        except httpx.HTTPError as err:
            note = f"no answer ({type(err).__name__})"
        return Answer(role, call.route, call.path, ok, (now() - t) * 1000, note)

    async def _check(self, r: Record, starts: float, roles: tuple[str, ...] = ROLES) -> Check:
        """The same requests to both versions at the same moments, and one as an ordinary visitor."""
        index, cfg = len(r.checks), self.cfg
        calls = self.app.round(index)

        async def later(k: int, call: Call, role: str) -> Answer:
            await asyncio.sleep(max(0.0, starts + k * cfg.window_seconds / len(calls) - now()))
            return await self._ask(call, role)

        async def visitor() -> str | None:
            try:
                return (await self.places.visit("GET", "/")).headers.get("x-version")
            except (httpx.HTTPError, TimeoutError, Closed):
                return None

        asked = [later(k, call, role) for k, call in enumerate(calls) for role in roles]
        got, *answers = await asyncio.gather(visitor(), *asked)
        await asyncio.sleep(max(0.0, starts + cfg.window_seconds - now()))
        windows = {}
        for role in ROLES:
            mine = [a for a in answers if a.role == role]
            ms, errors = [a.ms for a in mine], sum(not a.ok for a in mine)
            t = index * cfg.window_seconds
            windows[role] = Window(
                index, role, t, t + cfg.window_seconds, len(mine), errors, median(ms or [0.0]), p95(ms)
            )
        return Check(index, windows, answers, self.places.router.active, got)

    async def _learn(self, r: Record) -> tuple[Guardian, dict[str, Routes]]:
        """Only the old version is asked: what the new one does is not normal yet, and it is judged once it serves."""
        self._enter(r, "learning")
        old, seconds = r.old, self.cfg.baseline_windows * self.cfg.window_seconds
        note = r.say(
            "guardian", f"Measuring {old} for {seconds:g} s, to learn what normal looks like.", pending=True
        )
        for _ in range(self.cfg.baseline_windows):
            r.checks.append(await self._check(r, now(), (STABLE_VERSION,)))
        base = compute_baseline([c.windows[STABLE_VERSION] for c in r.checks])
        normal = route_baselines([_samples(c, STABLE_VERSION) for c in r.checks])
        for route, usual in normal.items():
            if usual.error_rate > self.steps.most_errors:
                raise Stopped(
                    f"{old} itself failed {usual.error_rate:.0%} of the test requests for {route}, so I cannot tell what "
                    "normal looks like."
                )
        r.finish(
            note,
            f"I measured {old} for {seconds:g} s to learn what normal looks like: {base.error_rate:.0%} of the test "
            f"requests failed, and 95 of 100 were answered within {base.p95_ms:.0f} ms.",
        )
        return Guardian(self.cfg, base), {role: Routes(self.cfg, normal, role) for role in ROLES}

    # -- watching --------------------------------------------------------------------------------------------------
    async def _watch(self, r: Record, guardian: Guardian, routes: dict[str, Routes]) -> None:
        self._send_visitors(r, RELEASE_VERSION)
        self._enter(r, "watching")
        text = f"Visitors now get {r.version}. {r.old} keeps running beside it, ready to take over."
        r.say("guardian", text, kind="switch")
        r.decide("guardian", f"Send visitors to {r.version}", "It runs, and it passed its first try.")
        first, recovering = len(r.checks), None
        while guardian.state not in (State.RESOLVED, State.UNRESOLVED):
            if r.serving == RELEASE_VERSION and self._settled(r, first, guardian.state == State.HEALTHY):
                return
            check = await self._check(r, now())
            found = {role: routes[role].look(check.index, _samples(check, role)) for role in ROLES}
            check.trouble = found[check.serving]
            d = guardian.observe(check.windows[check.serving], [t.reason for t in check.trouble])
            check.decision = d
            r.checks.append(check)
            self._tell(r, guardian, check, d)
            if d.action == "rollback":
                self._send_visitors(r, STABLE_VERSION)
                guardian.confirm_rollback(d, STABLE_VERSION)
                recovering = self._gone_back(r)
            elif recovering:
                last = [c for c in r.checks[-self.cfg.verify_windows :] if c.serving == STABLE_VERSION]
                good = sum(c.decision.verdict.status == "healthy" for c in last if c.decision)
                recovering.text = (
                    f"Checking that {r.old} is well: {good} of {self.cfg.verify_windows} good checks."
                )
        self._after_going_back(r, guardian, recovering)

    def _tell(self, r: Record, guardian: Guardian, check: Check, d: Decision) -> None:
        for event in d.events:
            if event.kind == "suspect":
                text, kind = self._first_bad(r, guardian, check), "warning"
                if (q := r.question) and q.keep is not False:  # the facts it was asked on have changed
                    text += (
                        " So I have not kept it: your answer came before this check."
                        if q.keep
                        else " My question has to wait."
                    )
                    if q.keep:
                        why = "The first check after the yes was bad."
                        r.decide("guardian", f"Do not keep {r.version} yet", why)
                    r.question = None
                    self._enter(r, "watching")
            elif event.kind == "cleared":
                text = f"{self.cfg.clear_windows} good checks in a row, so that was only a moment."
                kind = "good"
            elif event.kind == "no_signal":
                text, kind = "Too few answers to judge. That is not the same as good.", "note"
            else:
                continue
            r.say("guardian", text, kind=kind, facts=[f"k{check.index}"])

    def _first_bad(self, r: Record, guardian: Guardian, check: Check) -> str:
        w, other = check.windows[RELEASE_VERSION], check.windows[STABLE_VERSION]
        most, slowest = error_limit(guardian.baseline, self.cfg), latency_limit(guardian.baseline, self.cfg)
        if w.error_rate > most:
            return (
                f"First bad check. {w.errors} of {w.requests} test requests to {r.version} failed. The limit is "
                f"{most:.0%}. {r.old} failed {other.errors} of {other.requests} in the same seconds. I keep watching."
            )
        if w.p95_ms > slowest:
            return (
                f"First bad check. {r.version} is slow: 95 of 100 requests took up to {w.p95_ms:.0f} ms, and "
                f"{r.old} took {other.p95_ms:.0f} ms in the same seconds. I keep watching."
            )
        t = check.trouble[0]
        if t.errors:
            what = f"{t.window.errors} of the last {t.window.requests} test requests for {t.route} failed. The limit is {t.limit:.0%}."
        else:
            what = f"{t.route} is slow: 95 of 100 requests took up to {t.window.p95_ms:.0f} ms, where {t.normal_ms:.0f} ms is normal."
        return f"First bad check. {what} All requests together looked fine, so only this kind has trouble. I keep watching."

    def _gone_back(self, r: Record) -> Entry:
        self._enter(r, "recovering")
        bad = [f"k{c.index}" for c in r.compared() if c.decision and c.decision.verdict.status == "breach"]
        many = f"{len(bad)} bad checks" + (" in a row" if len(bad) == self.cfg.breach_windows else "")
        text = f"{many}. I sent all visitors back to {r.old}. You do not need to do anything."
        r.say("guardian", text, kind="bad", facts=bad)
        r.decide("guardian", f"Send everyone back to {r.old}", f"{many}.")
        return r.say("guardian", f"Checking that {r.old} is well.", pending=True)

    def _after_going_back(self, r: Record, guardian: Guardian, note: Entry) -> None:
        old, seen = r.old, r.checks[-1].visitor_got
        facts = [f"k{c.index}" for c in r.checks[-self.cfg.verify_windows :]]
        if guardian.state == State.RESOLVED and seen == old:
            r.outcome = "taken_back"
            why = f"{old} passed {self.cfg.verify_windows} good checks in a row, and a visitor gets {old} again."
            r.decide("guardian", "Call it recovered", why)
            return r.finish(note, f"Recovered. {why}", kind="good", facts=facts)
        r.outcome = "needs_person"
        why = f"{old} passed its checks, but a visitor got {seen or 'no answer'}."
        if guardian.state != State.RESOLVED:
            why = f"{old} is not well either, so {r.version} is probably not to blame."
        r.decide("guardian", "Call for a person", why)
        r.finish(note, f"Unresolved, needs a person. {why}", kind="bad", facts=facts)

    # -- keep it, or not? --------------------------------------------------------------------------------------------
    def _settled(self, r: Record, first: int, well: bool) -> bool:
        """After a good watch a person is asked. True when the watch is over: they answered, or it is too late for it.
        `well` is false while a bad check is open. It either clears or becomes a reason to go back."""
        done, enough, q = len(r.checks), first + self.steps.watch_windows, r.question
        until = enough + self.steps.decide_windows
        if q and q.keep is False:
            self._put_back(r, "as you asked", well)
        elif q and q.keep and well:
            self._keep(r)
        elif done >= until:
            why = "nobody answered in time" if q else "the time to decide is over"
            r.decide("guardian", f"Go back to {r.old}", f"{why[0].upper()}{why[1:]}.")
            self._put_back(r, f"because {why}", well)
        else:
            if well and done >= enough and q is None:
                self._ask_person(r, until)
            return False
        return True

    def _ask_person(self, r: Record, until: int) -> None:
        left = _minutes((until - len(r.checks)) * self.cfg.window_seconds)
        text = (
            f"{_how_it_did(r)}.{_what_that_tells(r)} Do you want to keep it? I go on watching. Without an answer within "
            f"{left}, visitors go back to {r.old}."
        )
        entry = r.say("guardian", text, kind="ask", facts=[f"k{c.index}" for c in r.checks[-3:]])
        r.question = Question(entry.seq, until)
        self._enter(r, "deciding")

    def _keep(self, r: Record) -> None:
        self.places.keep(r.version)
        r.slot, r.outcome = self.places.slot[STABLE_VERSION], "kept"
        text = (
            f"{r.version} stays. Every visitor gets it from now on, and it is what I go back to if a later release turns "
            "bad."
        )
        r.say("guardian", text, kind="good")

    def _put_back(self, r: Record, why: str, well: bool) -> None:
        self._send_visitors(r, STABLE_VERSION)
        r.outcome = "good" if well else "stopped"
        then = f"{_how_it_did(r)}, so you can release it again."
        if not well:
            then = f"{r.version} had a bad check a moment ago, so I do not call it good."
        r.say("guardian", f"Visitors are back on {r.old}, {why}. {then}", kind="good" if well else "bad")


def _where_visitors_are(r: Record) -> str:
    """When a release has no end. Until its first step is over it is not known whether the old version runs at all."""
    return "For visitors nothing has changed." if r.phase == "starting" else f"Visitors are on {r.old}."


def _how_it_did(r: Record) -> str:
    judged = [c.decision.verdict.status == "healthy" for c in r.compared() if c.decision]
    if all(judged):
        return f"{r.version} was good in all {len(judged)} checks"
    return f"{r.version} was good in {sum(judged)} of {len(judged)} checks, which is within the rules"


def _what_that_tells(r: Record) -> str:
    """A release that somebody was advised to make is also an experiment: this time only one thing was different."""
    before = r.after or {}
    if before.get("outcome") not in ("taken_back", "never_served"):
        return ""
    if before["version"] == r.version:
        return " It went wrong the last time, so that was probably not its fault."
    file = r.without["file"]
    return f" It is {before['version']} without the change in {file}, so that change was very likely the trouble."


def _samples(check: Check, role: str) -> Samples:
    by_route: dict[str, list[Sample]] = {}
    for a in check.answers:
        if a.role == role:
            by_route.setdefault(a.route, []).append(Sample(a.ok, a.ms))
    return by_route


def _minutes(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:g} seconds"
    return "a minute" if seconds < 90 else f"{seconds / 60:.0f} minutes"
