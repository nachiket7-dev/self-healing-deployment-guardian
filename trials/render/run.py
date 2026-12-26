"""Run the Render trials from a computer, show how they go and save what was measured.

    backend/.venv/bin/python trials/render/run.py asleep      # how long waking up takes; leave the three services alone for 20 min first
    backend/.venv/bin/python trials/render/run.py deploys     # five deploys, how long until each is live
    backend/.venv/bin/python trials/render/run.py broken      # a bad version is caught and traffic goes back
    backend/.venv/bin/python trials/render/run.py never       # a version that never starts leaves the old one serving
    backend/.venv/bin/python trials/render/run.py same        # ten minutes with the same version twice: no false alarm

The address and the key come from .env (see trials/keys.py)."""

from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from keys import read_keys  # noqa: E402

SLOTS = os.getenv(
    "TRIAL_SLOTS", "https://guardian-slot-a.onrender.com https://guardian-slot-b.onrender.com"
).split()
RESULTS = Path(os.getenv("TRIAL_RESULTS", Path(__file__).parent / "results"))


def save(name: str, data: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{datetime.now(UTC):%Y-%m-%d_%H%M}_{name}.json"
    path.write_text(
        json.dumps({"trial": name, "at": f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC", **data}, indent=1) + "\n"
    )
    print(f"saved {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")


def wake(address: str) -> dict:
    """Ask until the service itself answers. While one wakes up, Render answers 502 for it."""
    t, replies = time.monotonic(), []
    while (took := time.monotonic() - t) < 300:
        try:
            res = httpx.get(f"{address}/health", timeout=60)
            replies.append(res.status_code)
            if res.status_code == 200:
                took, up = time.monotonic() - t, res.json()["up_s"]
                # It only counts as waking up if the service started after we asked.
                return {
                    "service": address,
                    "first_answer_s": round(took, 1),
                    "was_asleep": up < took,
                    "replies": replies,
                }
        except (httpx.HTTPError, ValueError, KeyError) as err:
            replies.append(type(err).__name__)
        time.sleep(1)
    raise SystemExit(f"{address} did not answer within 5 minutes: {replies[-3:]}")


def asleep(web: httpx.Client) -> dict:
    """Wake all three at once, as a visitor would."""
    addresses = [str(web.base_url).rstrip("/"), *SLOTS]
    with ThreadPoolExecutor(len(addresses)) as pool:
        return {"services": list(pool.map(wake, addresses))}


def trial(web: httpx.Client, name: str) -> dict:
    asleep(web)  # a sleeping slot would look like one with no version in it
    boot = web.post(f"/start/{name}").raise_for_status().json()["boot"]
    shown, visits, misses, next_look = 0, [], 0, 0.0
    while True:
        try:
            if name == "broken":  # be a visitor, to see the switch from outside
                v = web.get("/visit").json()
                visits.append([round(time.time(), 2), v["version"], v.get("status")])
            if time.monotonic() >= next_look:
                next_look = time.monotonic() + 3
                state = web.get("/status").raise_for_status().json()
                if state["boot"] != boot:
                    return {
                        "error": "Render restarted the guardian in the middle",
                        "pass": False,
                        "visits": visits,
                    }
                for t, text in state["log"][shown:]:
                    print(f"  {t:7.1f} s  {text}", flush=True)
                shown = len(state["log"])
                if state["status"] != "running":
                    keep = {k: state[k] for k in ("status", "error", "peak_memory_mb", "log") if k in state}
                    return {**state["result"], **keep, **({"visits": visits} if visits else {})}
            misses = 0
        except (httpx.HTTPError, ValueError, KeyError) as err:
            misses += 1
            print(f"  no answer from the guardian ({type(err).__name__})", flush=True)
            if misses > 60:
                return {"error": "The guardian stopped answering", "pass": False, "visits": visits}
        time.sleep(0.5)


def main() -> None:
    names = sys.argv[1:]
    if not names or any(n not in ("asleep", "deploys", "broken", "never", "same") for n in names):
        sys.exit(__doc__)
    keys = read_keys("GUARDIAN_URL", "GUARDIAN_KEY")
    with httpx.Client(
        base_url=keys["GUARDIAN_URL"], headers={"X-Guardian-Key": keys["GUARDIAN_KEY"]}, timeout=30
    ) as web:
        for name in names:
            print(name, flush=True)
            found = asleep(web) if name == "asleep" else trial(web, name)
            save(name, found)
            short = {
                k: v
                for k, v in found.items()
                if k not in ("windows", "visits", "log", "tries", "events", "columns")
            }
            print(json.dumps(short, indent=1))


if __name__ == "__main__":
    main()
