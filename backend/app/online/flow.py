"""One real release, from the first look at the two places to the end of the watch.

The guardian deploys the new version beside the one that is serving, sends both the same test requests, and lets the
same `Guardian` as everywhere else judge the one that visitors get. It switches back without asking, and calls that a
success only after the old version was checked."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from statistics import median

import httpx

from ..domain.guardian import Guardian
from ..domain.policy import PolicyConfig, ReleaseConfig, Window, compute_baseline
from ..domain.router import RELEASE_VERSION, STABLE_VERSION, Router
from ..domain.state_machine import State
from .catalog import App, Call
from .record import Answer, Check, Entry, Record, clean, p95
from .slots import FINISHED, HostError, Slots

SLOT_OF = {STABLE_VERSION: "a", RELEASE_VERSION: "b"}
now = time.monotonic


class Stopped(Exception):
    """The release cannot go on. The text says why, for the person who started it."""


class Releases:
    """Runs one release at a time, and remembers the last one until the service restarts."""

    def __init__(
        self,
        app: App,
        slots: Slots,
        web: httpx.AsyncClient,
        cfg: PolicyConfig | None = None,
        steps: ReleaseConfig | None = None,
        explain: Callable[[Record], Awaitable[None]] | None = None,
    ):
        self.app, self.slots, self.web = app, slots, web
        self.cfg, self.steps = cfg or PolicyConfig(), steps or ReleaseConfig()
        self.explain = explain
        if (
            len(app.calls) < self.cfg.min_requests
        ):  # every check would be "too few to judge", which is not good
            raise ValueError(
                f"{app.name} lists {len(app.calls)} requests, and a check needs {self.cfg.min_requests}."
            )
        self.router = Router(STABLE_VERSION)
        self.last: Record | None = None
        self._tasks: set[asyncio.Task] = set()

    # -- what the server calls -------------------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self.last is not None and self.last.phase != "ended"

    def plan(self, version: str) -> list[str]:
        """What will happen, before anyone agrees to it. The numbers are the ones the rules use."""
        cfg, old = self.cfg, self.app.serving
        routes, each = len(self.app.requests), len(self.app.calls)
        watched = self.steps.watch_windows * cfg.window_seconds
        learning = cfg.baseline_windows * cfg.window_seconds
        return [
            f"I start {version} beside {old}, try each of the {routes} kinds of test request on it once, and measure "
            f"{old} for {learning:g} seconds to learn what normal looks like. Visitors stay on {old}.",
            f"Then visitors get {version}. For {watched / 60:g} minutes I send both versions the same {each} test "
            f"requests every {cfg.window_seconds:g} seconds and compare them.",
            f"After {cfg.breach_windows} bad checks in a row, or {cfg.flap_breaches} of the last {cfg.flap_span}, "
            f"I send everyone back to {old} without asking, and check that {old} is well.",
            f"If {version} stays good, I say so and put {old} back, so that the place is free for the next try.",
        ]

    def start(self, version: str) -> Record:
        if self.busy:
            raise RuntimeError(f"Release {self.last.version} is still going.")
        if version not in self.app.releases:
            raise ValueError(f"{self.app.name} has no release {version}.")
        self.last = Record((self.last.id if self.last else 0) + 1, self.app, version)
        self.last.say(
            "you", f"Started release {version}, {self.last.shown()['title'].lower()}.", kind="started"
        )
        self.spawn(self._run(self.last))
        return self.last

    def spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)  # a task that nothing holds on to can vanish half-way
        task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def visit(self, method: str, path: str) -> httpx.Response:
        """What a visitor gets: the answer of whichever version the router points at."""
        base = self.slots.urls.get(SLOT_OF[self.router.active])
        if base is None:
            await self.slots.find()
            base = self.slots.urls[SLOT_OF[self.router.active]]
        async with asyncio.timeout(self.cfg.request_timeout_ms / 1000):
            return await self.web.request(method, httpx.URL(base).copy_with(path=path))

    # -- the release -----------------------------------------------------------------------------------------------
    async def _run(self, r: Record) -> None:
        try:
            await self._prepare(r)
            if not await self._deploy_new(r):
                return
            guardian = await self._learn(r)
            await self._watch(r, guardian)
            if self.explain and r.outcome in ("taken_back", "needs_person"):
                r.phase = "explaining"
                await self.explain(r)
        except (Stopped, HostError) as err:
            self._give_up(r, str(err))
        except Exception as err:  # it must end with a reason, never in silence
            self._give_up(r, f"Something broke in the guardian itself ({type(err).__name__}).")
            raise
        finally:
            self._send_visitors(r, STABLE_VERSION)
            for entry in r.thread:
                entry.pending = False
            r.phase = "ended"

    def _give_up(self, r: Record, why: str) -> None:
        self._send_visitors(r, STABLE_VERSION)
        if r.outcome is None:
            r.outcome = "stopped"
            r.say(
                "guardian",
                f"{why} The release ends here, without a result. Visitors are on {self.app.serving}.",
                kind="bad",
            )

    def _send_visitors(self, r: Record, role: str) -> None:
        if self.router.active != role:
            self.router.switch(role)
        r.serving = role

    # -- deploying -------------------------------------------------------------------------------------------------
    async def _answering(self, slot: str, wait_s: float = 5) -> str | None:
        """Which version answers there right now. None while nothing does: a waking service answers 502."""
        try:
            async with asyncio.timeout(wait_s):
                res = await self.web.get(f"{self.slots.urls[slot]}/health")
            return str(res.json()["version"]) if res.status_code == 200 else None
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            return None

    async def _woken(self, slot: str) -> str | None:
        t = now()
        while (found := await self._answering(slot)) is None and now() - t < self.steps.wake_timeout_s:
            await asyncio.sleep(1)
        return found

    async def _prepare(self, r: Record) -> None:
        """Wake both places, and make sure that the version visitors should get is really there."""
        old, t = self.app.serving, now()
        await self.slots.find()
        note = r.say("guardian", "Looking whether both places for the app are awake.", pending=True)
        there = await asyncio.gather(*(self._woken(slot) for slot in ("a", "b")))
        waited = now() - t
        if None in there:
            r.finish(note, "One of the two places for the app does not answer.")
        elif waited > 5:
            r.finish(
                note, f"Both places for the app were asleep or slow. They answered after {waited:.0f} s."
            )
        else:
            r.finish(note, "Both places for the app are awake.")
        if there[0] != old:
            note = r.say("guardian", f"{old} is not in its place, so I put it back first.", pending=True)
            took = await self._deploy(old, STABLE_VERSION)
            r.finish(note, f"{old} was not in its place, so I put it back first. That took {took:.0f} s.")

    async def _deploy(self, version: str, role: str) -> float:
        """Start a version in a place and wait until it is the one that answers there."""
        slot, t = SLOT_OF[role], now()
        deploy_id, status, streak = await self.slots.deploy(slot, version), "", 0
        while now() - t < self.steps.deploy_timeout_s:
            streak = streak + 1 if await self._answering(slot) == version else 0
            if status not in FINISHED:
                status = await self.slots.status(slot, deploy_id)
            if status == "live" and streak >= self.steps.live_answers:
                return now() - t
            if status in FINISHED - {"live"}:
                raise Stopped(f"{version} did not start. Render calls it “{status.replace('_', ' ')}”.")
            await asyncio.sleep(min(1.0, self.cfg.window_seconds / 5))
        if status not in FINISHED:
            await self.slots.cancel(slot, deploy_id)
        raise Stopped(f"{version} was not up after {self.steps.deploy_timeout_s:.0f} s, so I gave up.")

    async def _deploy_new(self, r: Record) -> bool:
        """Get the new version up and tried once. If that fails, no visitor was ever sent to it."""
        old, new, r.phase = self.app.serving, r.version, "deploying"
        note = r.say("guardian", f"Render is starting {new}. Visitors stay on {old}.", pending=True)
        try:
            took = await self._deploy(new, RELEASE_VERSION)
        except Stopped as err:
            r.outcome = "never_served"
            r.finish(note, f"{err} No visitor was ever sent to it.", kind="bad")
            return False
        r.finish(
            note, f"{new} is up after {took:.0f} s, and says that it is {new}. Visitors are still on {old}."
        )
        tries = [await self._ask(call, RELEASE_VERSION) for call in self.app.first_try()]
        if failed := [a for a in tries if not a.ok]:
            r.outcome = "never_served"
            text = f"{new} failed its first try. {failed[0].route} gave: {failed[0].note}. No visitor was ever sent to it."
            r.say("guardian", text, kind="bad")
            return False
        r.say("guardian", f"First try passed: {new} answered each of the {len(tries)} kinds of test request.")
        return True

    # -- measuring -------------------------------------------------------------------------------------------------
    async def _ask(self, call: Call, role: str) -> Answer:
        """One test request, straight to one version. These requests are known to be good, so a 404 is a failure too."""
        t, note, ok = now(), "", False
        try:
            async with asyncio.timeout(self.cfg.request_timeout_ms / 1000):
                res = await self.web.request(call.method, self.slots.urls[SLOT_OF[role]] + call.path)
            ok = res.status_code < 400
            if not ok:
                note = clean(f"{res.status_code} {res.text if len(res.text) < 500 else ''}")
        except TimeoutError:
            note = f"no answer within {self.cfg.request_timeout_ms / 1000:g} s"
        except httpx.HTTPError as err:
            note = f"no answer ({type(err).__name__})"
        return Answer(role, call.route, call.path, ok, (now() - t) * 1000, note)

    async def _check(self, r: Record, starts: float, roles: tuple[str, ...] = tuple(SLOT_OF)) -> Check:
        """The same requests to both versions at the same moments, and one as an ordinary visitor."""
        index, cfg = len(r.checks), self.cfg
        calls = self.app.round(index)

        async def later(k: int, call: Call, role: str) -> Answer:
            await asyncio.sleep(max(0.0, starts + k * cfg.window_seconds / len(calls) - now()))
            return await self._ask(call, role)

        async def visitor() -> str | None:
            try:
                return (await self.visit("GET", "/")).headers.get("x-version")
            except (httpx.HTTPError, TimeoutError):
                return None

        asked = [later(k, call, role) for k, call in enumerate(calls) for role in roles]
        got, *answers = await asyncio.gather(visitor(), *asked)
        await asyncio.sleep(max(0.0, starts + cfg.window_seconds - now()))
        windows = {}
        for role in SLOT_OF:
            mine = [a for a in answers if a.role == role]
            ms, errors = [a.ms for a in mine], sum(not a.ok for a in mine)
            t = index * cfg.window_seconds
            windows[role] = Window(
                index, role, t, t + cfg.window_seconds, len(mine), errors, median(ms or [0.0]), p95(ms)
            )
        return Check(index, windows, answers, self.router.active, got)

    async def _learn(self, r: Record) -> Guardian:
        """Only the old version is asked: what the new one does is not normal yet, and it is judged once it serves."""
        r.phase = "learning"
        old, seconds = self.app.serving, self.cfg.baseline_windows * self.cfg.window_seconds
        note = r.say(
            "guardian", f"Measuring {old} for {seconds:g} s, to learn what normal looks like.", pending=True
        )
        for _ in range(self.cfg.baseline_windows):
            r.checks.append(await self._check(r, now(), (STABLE_VERSION,)))
        base = compute_baseline([c.windows[STABLE_VERSION] for c in r.checks])
        r.finish(
            note,
            f"I measured {old} for {seconds:g} s to learn what normal looks like: {base.error_rate:.0%} of the test "
            f"requests failed, and 95 of 100 were answered within {base.p95_ms:.0f} ms.",
        )
        return Guardian(self.cfg, base)

    async def _watch(self, r: Record, guardian: Guardian) -> None:
        old, new, cfg = self.app.serving, r.version, self.cfg
        self._send_visitors(r, RELEASE_VERSION)
        r.phase = "watching"
        r.say(
            "guardian",
            f"Visitors now get {new}. {old} keeps running beside it, ready to take over.",
            kind="switch",
        )
        recovering, first = None, len(r.checks)
        while guardian.state not in (State.RESOLVED, State.UNRESOLVED):
            # Not while a bad check is still open: it either clears or becomes a reason to go back.
            if guardian.state == State.HEALTHY and len(r.checks) - first >= self.steps.watch_windows:
                return self._good(r, first)
            check = await self._check(r, now())
            d = check.decision = guardian.observe(check.windows[self.router.active])
            r.checks.append(check)
            key = f"k{check.index}"
            for event in d.events:
                if event.kind == "suspect":
                    r.say("guardian", self._first_bad(r, check), kind="warning", facts=[key])
                if event.kind == "cleared":
                    r.say(
                        "guardian",
                        f"{cfg.clear_windows} good checks in a row. {new} stays.",
                        kind="good",
                        facts=[key],
                    )
                if event.kind == "no_signal":
                    r.say("guardian", "Too few answers to judge. That is not the same as good.", facts=[key])
            if d.action == "rollback":
                self._send_visitors(r, STABLE_VERSION)
                guardian.confirm_rollback(d, STABLE_VERSION)
                r.phase = "recovering"
                bad = [
                    f"k{c.index}"
                    for c in r.compared()
                    if c.decision and c.decision.verdict.status == "breach"
                ]
                many = (
                    f"{len(bad)} bad checks in a row"
                    if len(bad) == cfg.breach_windows
                    else f"{len(bad)} bad checks"
                )
                r.say(
                    "guardian",
                    f"{many}. I sent all visitors back to {old}. You do not need to do anything.",
                    kind="bad",
                    facts=bad,
                )
                recovering = r.say("guardian", f"Checking that {old} is well.", pending=True)
            elif recovering:
                good = sum(
                    c.decision.verdict.status == "healthy"
                    for c in r.checks[-cfg.verify_windows :]
                    if c.serving == STABLE_VERSION and c.decision
                )
                recovering.text = f"Checking that {old} is well: {good} of {cfg.verify_windows} good checks."
        self._after_going_back(r, guardian, recovering)

    def _first_bad(self, r: Record, check: Check) -> str:
        w, other = check.windows[RELEASE_VERSION], check.windows[STABLE_VERSION]
        if w.error_rate > self.cfg.error_rate_limit:
            return (
                f"First bad check. {w.errors} of {w.requests} test requests to {r.version} failed. The limit is "
                f"{self.cfg.error_rate_limit:.0%}. {self.app.serving} failed {other.errors} of {other.requests} in the "
                "same seconds. I keep watching."
            )
        return (
            f"First bad check. {r.version} is slow: 95 of 100 requests took up to {w.p95_ms:.0f} ms, and "
            f"{self.app.serving} took {other.p95_ms:.0f} ms in the same seconds. I keep watching."
        )

    def _good(self, r: Record, first: int) -> None:
        r.outcome = "good"
        facts = [f"k{c.index}" for c in r.checks[-3:]]
        self._send_visitors(r, STABLE_VERSION)
        judged = [c.decision.verdict.status == "healthy" for c in r.checks[first:] if c.decision]
        text = f"{r.version} stayed good for {len(judged)} checks."
        if not all(judged):
            text = (
                f"{r.version} was good in {sum(judged)} of {len(judged)} checks, which is within the rules."
            )
        text += f" Visitors are back on {self.app.serving}, as planned, so that the place is free for the next try."
        r.say("guardian", text, kind="good", facts=facts)

    def _after_going_back(self, r: Record, guardian: Guardian, note: Entry) -> None:
        old, seen = self.app.serving, r.checks[-1].visitor_got
        facts = [f"k{c.index}" for c in r.checks[-self.cfg.verify_windows :]]
        if guardian.state == State.RESOLVED and seen == old:
            r.outcome = "taken_back"
            text = f"Recovered. {old} passed {self.cfg.verify_windows} good checks in a row, and a visitor gets {old} again."
            return r.finish(note, text, kind="good", facts=facts)
        r.outcome = "needs_person"
        why = f"{old} passed its checks, but a visitor got {seen or 'no answer'}."
        if guardian.state != State.RESOLVED:
            why = f"{old} is not well either, so {r.version} is probably not to blame."
        r.finish(note, f"Unresolved, needs a person. {why}", kind="bad", facts=facts)
