"""Stands in for the guardian in the Render trial, on the same small free server the real one will have.

It deploys to the two slots, sends both the same requests, and judges them with the guardian's real rules. One trial
runs at a time. Everything but /health needs the key."""

from __future__ import annotations

import asyncio
import hmac
import os
import resource
import secrets
import sys
import time
from collections import Counter
from statistics import median, quantiles

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from slots import FINISHED, Slots

from app.domain.guardian import Guardian
from app.domain.policy import PolicyConfig, Window, compute_baseline, judge_window
from app.domain.router import RELEASE_VERSION, STABLE_VERSION, Router
from app.domain.state_machine import State

now = time.monotonic
CFG = PolicyConfig()
SPEED = float(
    os.getenv("TRIAL_SPEED", "1")
)  # above 1 only shortens the waits, for the rehearsal on a computer
EACH = 25  # requests to each version in one window: 5 a second, a little above the 20 the rules need
SAME_WINDOWS = int(600 / CFG.window_seconds / SPEED)  # 10 minutes
SLOT_OF = {STABLE_VERSION: "a", RELEASE_VERSION: "b"}

STARTED, BOOT = now(), secrets.token_hex(4)  # a new BOOT means Render restarted this service
slots = Slots(os.environ["RENDER_API_KEY"], os.getenv("RENDER_API", "https://api.render.com/v1"))
web = httpx.AsyncClient(timeout=30)
router = Router(STABLE_VERSION)
job: dict = {"name": None, "status": "idle", "log": [], "result": {}}


def say(text: str) -> None:
    job["log"].append([round(now() - job["t0"], 1), text])


# -- deploying ---------------------------------------------------------------------------------------------------------
async def answering(slot: str, wait_s: float = 5) -> str:
    """Which version answers in this slot right now."""
    try:
        async with asyncio.timeout(wait_s):
            res = await web.get(f"{slots.urls[slot]}/health")
        return res.json()["version"] if res.status_code == 200 else f"status {res.status_code}"
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError):
        return "no answer"


async def release(slot: str, version: str, give_up_s: float) -> dict:
    """Deploy a version and note, about once a second, who answers. Live means five answers in a row from it."""
    t0, seen, steps, streak, live_s = now(), Counter(), [], [], None
    deploy_id, status = await slots.deploy(slot, version), ""
    while (t := now() - t0) < give_up_s:
        who = await answering(slot)
        seen[who] += 1
        streak = [*streak, t] if who == version else []
        if len(streak) == 5:
            live_s = round(streak[0], 1)
        if status not in FINISHED and (new := await slots.status(slot, deploy_id)) != status:
            status = new
            steps.append([round(now() - t0, 1), status])
        if status in FINISHED and (status != "live" or live_s is not None):
            break
        await asyncio.sleep(1)
    if status not in FINISHED:
        await slots.cancel(slot, deploy_id)
        steps.append([round(now() - t0, 1), "cancelled by the trial"])
    say(
        f"slot {slot}: {version} "
        + (f"live after {live_s} s" if live_s is not None else f"did not go live ({status})")
    )
    return {"version": version, "live_s": live_s, "steps": steps, "answers": dict(seen)}


async def ready(slot: str, version: str) -> None:
    if await answering(slot, 120) != version and (await release(slot, version, 900))["live_s"] is None:
        raise RuntimeError(f"Could not get {version} into slot {slot}.")


# -- watching ----------------------------------------------------------------------------------------------------------
async def beat(role: str, index: int, starts: float) -> tuple[Window, Counter]:
    """One window of requests to one version, evenly spread, each given the usual two seconds to answer."""
    took, codes = [], Counter()

    async def ask(k: int) -> None:
        await asyncio.sleep(max(0.0, starts + k * CFG.window_seconds / EACH - now()))
        t = now()
        try:
            async with asyncio.timeout(CFG.request_timeout_ms / 1000):
                codes[(await web.get(f"{slots.urls[SLOT_OF[role]]}/books")).status_code] += 1
        except TimeoutError:
            codes["timeout"] += 1
        except httpx.HTTPError as err:
            codes[type(err).__name__] += 1
        took.append((now() - t) * 1000)

    await asyncio.gather(*(ask(k) for k in range(EACH)))
    errors = sum(n for code, n in codes.items() if not isinstance(code, int) or code >= 500)
    p95 = quantiles(took, n=20, method="inclusive")[18]
    t = index * CFG.window_seconds
    return Window(index, role, t, t + CFG.window_seconds, len(took), errors, median(took), p95), codes


async def watch(windows: int) -> dict:
    """Four windows of the old version for the baseline, then judge whichever version is serving visitors."""
    t0, cpu0, rows, tasks, decided = now() + 0.2, time.process_time(), [], [], None
    stable: list[Window] = []
    guardian, events, codes = None, [], {STABLE_VERSION: Counter(), RELEASE_VERSION: Counter()}
    total = CFG.baseline_windows + windows
    for i in range(total + 1):
        if i < total:
            starts = t0 + i * CFG.window_seconds
            await asyncio.sleep(max(0.0, starts - now()))
            tasks.append(asyncio.gather(*(beat(role, i, starts) for role in SLOT_OF)))
        if i == 0:
            continue
        (old, old_codes), (new, new_codes) = await tasks[i - 1]
        codes[STABLE_VERSION] += old_codes
        codes[RELEASE_VERSION] += new_codes
        row = [old.index] + [round(x, 1) for w in (old, new) for x in (w.p50_ms, w.p95_ms, w.errors)]
        if old.index < CFG.baseline_windows:
            stable.append(old)
            rows.append([*row, "baseline", "baseline"])
            continue
        guardian = guardian or Guardian(CFG, compute_baseline(stable))
        d = guardian.observe(old if router.active == STABLE_VERSION else new)
        if d.action == "rollback":
            decided = now()
            router.switch(STABLE_VERSION)
            guardian.confirm_rollback(d, STABLE_VERSION)
        rows.append([*row, d.verdict.status, str(d.state_after)])
        for e in d.events:
            events.append([e.window_index, e.kind, e.reason])
            say(f"window {e.window_index}: {e.label}")
        if decided and guardian.state in (State.RESOLVED, State.UNRESOLVED):
            break
    await asyncio.gather(*tasks)  # the window already on its way when the watch ended
    baseline = compute_baseline(stable)
    judged = [r for r in rows if r[7] != "baseline"]
    again = [
        judge_window(Window(r[0], "v1", 0, 0, EACH, r[3], r[1], r[2]), baseline, CFG).status for r in judged
    ]
    return {
        "columns": "window, old p50, old p95, old errors, new p50, new p95, new errors, verdict, state",
        "windows": rows,
        "events": events,
        "answers": {role: {str(k): n for k, n in c.items()} for role, c in codes.items()},
        "judged_windows": len(judged),
        "bad_windows": sum(r[7] == "breach" for r in judged),
        "old_version_windows_that_would_be_bad": again.count("breach"),
        "switched_back": decided is not None,
        "end": str(guardian.state),
        "processor_share": round((time.process_time() - cpu0) / (now() - t0), 3),
    }


# -- the trials --------------------------------------------------------------------------------------------------------
async def deploys() -> dict:
    await ready("b", "good-2")
    tries = [await release("b", f"good-{1 + n % 2}", 900) for n in range(5)]
    fast = sum(t["live_s"] is not None and t["live_s"] <= 180 for t in tries)
    return {"tries": tries, "within_3_minutes": fast, "pass": fast >= 4}


async def same() -> dict:
    await ready("a", "good-1")
    await ready("b", "good-1")
    router.switch(RELEASE_VERSION)
    seen = await watch(SAME_WINDOWS)
    return {**seen, "pass": not seen["switched_back"]}


async def broken() -> dict:
    await ready("a", "good-1")
    deployed = await release("b", "broken", 900)
    if deployed["live_s"] is None:
        return {"deploy": deployed, "pass": False}
    router.switch(RELEASE_VERSION)
    seen = await watch(40)
    return {"deploy": deployed, **seen, "pass": seen["switched_back"] and seen["end"] == "resolved"}


async def never() -> dict:
    await ready("b", "good-1")
    bad = await release("b", "never-starts", 360 / SPEED)
    after = await release("b", "good-2", 900)  # is the slot still usable afterwards?
    return {
        "deploy": bad,
        "next_deploy": after,
        "pass": set(bad["answers"]) == {"good-1"} and bool(after["live_s"]),
    }


TRIALS = {f.__name__: f for f in (deploys, same, broken, never)}


async def run(name: str) -> None:
    try:
        router.switch(STABLE_VERSION)
        await slots.find()
        for slot in ("a", "b"):
            t = now()
            who = await answering(slot, 180)
            say(f"slot {slot} answered after {now() - t:.1f} s: {who}")
        job.update(result=await TRIALS[name](), status="done")
    except Exception as err:  # the trial must end with a reason, not in silence
        job.update(status="failed", error=f"{type(err).__name__}: {err}")
    finally:
        router.switch(STABLE_VERSION)


# -- the calls ---------------------------------------------------------------------------------------------------------
def locked(x_guardian_key: str = Header("")) -> None:
    if not hmac.compare_digest(x_guardian_key.encode(), os.environ["GUARDIAN_KEY"].encode()):
        raise HTTPException(401, "This guardian is locked.")


api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
running: set[asyncio.Task] = set()


@api.get("/health")
def health() -> dict:
    return {"version": "guardian-trial", "up_s": round(now() - STARTED, 1)}


@api.post("/start/{name}", dependencies=[Depends(locked)])
async def start(name: str) -> dict:
    if name not in TRIALS:
        raise HTTPException(404, f"Trials: {', '.join(TRIALS)}.")
    if job["status"] == "running":
        raise HTTPException(409, f"{job['name']} is still running.")
    job.clear()
    job.update(name=name, status="running", log=[], result={}, t0=now())
    task = asyncio.create_task(run(name))
    running.add(task)
    task.add_done_callback(running.discard)
    return {"boot": BOOT}


@api.get("/status", dependencies=[Depends(locked)])
def status() -> dict:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform == "linux" else 1024**2)
    shown = {k: v for k, v in job.items() if k != "t0"}
    return {"boot": BOOT, "up_s": round(now() - STARTED, 1), "peak_memory_mb": round(peak), **shown}


@api.get("/visit", dependencies=[Depends(locked)])
async def visit() -> dict:
    """What a visitor gets: the version the router points at."""
    if not slots.urls:
        return {"version": None}
    try:
        async with asyncio.timeout(CFG.request_timeout_ms / 1000):
            res = await web.get(f"{slots.urls[SLOT_OF[router.active]]}/books")
        return {"version": res.headers.get("x-version"), "status": res.status_code}
    except (httpx.HTTPError, TimeoutError):
        return {"version": None, "status": 504}
