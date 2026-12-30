"""Runs the cases of the second measurement for real and keeps what was seen. What was recorded for the first one stays
as it is.

    backend/.venv/bin/python trials/helper/record.py                  # every case that has no recording yet
    backend/.venv/bin/python trials/helper/record.py bikes-03         # only these, also if there is one already
    backend/.venv/bin/python trials/helper/record.py --prove          # each release again without one of its changes

A case is recorded once, by the real guardian with its real limits. --prove shows that the known answers are true: a
release that somebody broke runs well only without the change that is to blame, and an innocent one runs well on
another day. It takes a faster clock, because only good or bad counts there."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "backend")]

from app.online.helper.model import story  # noqa: E402
from cases import NEW, OLD, Case, build  # noqa: E402
from recorded import load, path_of, save  # noqa: E402
from rounds import SECOND  # noqa: E402
from world import release, today  # noqa: E402

AT_ONCE = 13
# Every request opens a connection of its own, and a computer has only so many. With the faster clock there are five
# times as many requests, and with thirteen releases at once they ran out.
AT_ONCE_TO_PROVE = 6
TRIES = 4
PROOF = SECOND.recordings / "proof.json"


def record(case: Case) -> str:
    """The first run that ends the way the case is meant to. A fault that comes and goes can also show too early."""
    ended = []
    while len(ended) < TRIES:
        r = asyncio.run(release(case, turn=len(ended)))
        ended.append(r.outcome)
        if r.outcome == case.ends:
            save(case, r)
            if story(load(case.key)) != story(r):
                path_of(case.key).unlink()
                return "NOT KEPT, because it does not come back the same"
            before = f", but first {ended[:-1]}" if ended[1:] else ""
            return f"{r.outcome} after {len(r.checks)} checks{before}"
    return f"NOT KEPT, because it ended as {ended} and not as {case.ends}"


def variants(case: Case) -> list[str]:
    """What to release to prove a case: the release without each of its changes, and an innocent one also as it is."""
    return [v for v in build(case).versions if v != OLD and (v != NEW or not case.blame)]


def try_again(case: Case, version: str) -> str:
    return asyncio.run(release(case, version, seconds=1, watch=12, quiet=True)).outcome


def in_its_own_process(*args: str) -> str:
    done = subprocess.run([sys.executable, __file__, "--one", *args], capture_output=True, text=True)
    return done.stdout.strip() or f"FAILED: {done.stderr.strip()[-600:]}"


def main() -> None:
    args = sys.argv[1:]
    cases = SECOND.cases
    if args[:1] == ["--one"]:
        case = cases[args[1]]
        print(record(case) if len(args) == 2 else try_again(case, args[2]))
        return
    prove, t = "--prove" in args, time.monotonic()
    named = [a for a in args if a != "--prove"]
    chosen = [cases[k] for k in named] or [c for c in cases.values() if prove or not path_of(c.key).exists()]
    jobs = [(c.key, v) for c in chosen for v in variants(c)] if prove else [(c.key,) for c in chosen]
    with ThreadPoolExecutor(AT_ONCE_TO_PROVE if prove else AT_ONCE) as pool:
        results = list(pool.map(lambda job: in_its_own_process(*job), jobs))
    for job, said in zip(jobs, results, strict=True):
        print(*job, said, sep="  ")
    if prove:
        known = json.loads(PROOF.read_text())["ended"] if PROOF.exists() else {}
        for (key, version), said in zip(jobs, results, strict=True):
            known.setdefault(key, {})[version] = said
        PROOF.parent.mkdir(exist_ok=True)
        PROOF.write_text(json.dumps({"on": today(), "ended": known}, indent=1) + "\n")
    print(f"{len(jobs)} releases in {time.monotonic() - t:.0f} s")


if __name__ == "__main__":
    main()
