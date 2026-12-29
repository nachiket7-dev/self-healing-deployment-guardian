"""Tries the helper's advice on the code: what its words describe is done to a copy of the release, and that copy is
released like any other.

    backend/.venv/bin/python trials/helper/advice.py                # everything that has not been tried yet
    backend/.venv/bin/python trials/helper/advice.py cinema-03      # only this one, once more

results/advice.json holds each change as it was made, old text and new text, and how the release with it ended. Where the
advice says what to do but not how, the smallest change that does it was made. Advice that names no change is not in it."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "backend")]

from cases import Case, Edit, all_cases, base, edited  # noqa: E402
from world import release  # noqa: E402

TRIED = HERE / "results" / "advice.json"
AT_ONCE = 6


def with_advice(case: Case, changes: dict[str, list]) -> Case:
    """The release with the advice followed: the same changes, and what the advice does to them or to other files. A file
    that is the old one again is no change any more."""
    more = {file: tuple((old, new) for old, new in swaps) for file, swaps in changes.items()}
    edits = [replace(e, swaps=e.swaps + more.pop(e.file, ())) for e in case.edits]
    edits += [Edit(file, "What the helper said", swaps) for file, swaps in more.items()]
    old = base(case.app)
    return replace(case, edits=tuple(e for e in edits if edited(old[e.file], e) != old[e.file]), outside=None)


def in_its_own_process(key: str) -> str | None:
    done = subprocess.run([sys.executable, __file__, "--one", key], capture_output=True, text=True)
    if done.returncode:
        print(f"{key} could not be tried: {done.stderr.strip()[-600:]}")
    return done.stdout.strip() or None


def main() -> None:
    args, tried = sys.argv[1:], json.loads(TRIED.read_text())
    if args[:1] == ["--one"]:
        advice = tried[args[1]]
        case = with_advice(all_cases()[args[1]], advice["changes"])
        print(asyncio.run(release(case, seconds=1, watch=12, around=advice.get("surroundings"))).outcome)
        return
    todo = args or [key for key, advice in tried.items() if "ended" not in advice]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for key, ended in zip(todo, pool.map(in_its_own_process, todo), strict=True):
            if ended:
                tried[key]["ended"] = ended
                print(key, ended, sep="  ")
    TRIED.write_text(json.dumps(tried, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
