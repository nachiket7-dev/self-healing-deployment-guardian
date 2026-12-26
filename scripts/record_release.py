"""Start a release on a running guardian and save what the page would have seen, moment by moment.

    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 "Why did only some books fail?"

The page plays these files back when it runs without a guardian (`npm run dev:mock`). A question after the version is
asked once the release has ended. Nothing in a recording is written by hand."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trials"))

import httpx  # noqa: E402
from keys import read_keys  # noqa: E402

OUT = ROOT / "frontend/src/lib/recordings"


def main(base: str, version: str, *questions: str) -> None:
    headers = {"X-Guardian-Key": read_keys("GUARDIAN_KEY")["GUARDIAN_KEY"]}
    frames: list[dict] = []
    with httpx.Client(base_url=base, timeout=30, headers=headers) as web:

        def follow(until) -> dict:
            """One frame each time something that shows has changed."""
            while True:
                release = web.get("/api/room").json()["release"]
                keys = list(release["facts"])
                frame = {k: release[k] for k in ("phase", "outcome", "serving", "thread")}
                frame |= {"windows": len(release["windows"]), "facts": keys}
                if not frames or {k: v for k, v in frames[-1].items() if k != "at_s"} != frame:
                    frames.append({"at_s": round(time.monotonic() - t0, 1), **frame})
                if until(release):
                    return release
                time.sleep(0.3)

        t0 = time.monotonic()
        web.post("/api/releases", json={"version": version}).raise_for_status()
        last = follow(lambda r: r["phase"] == "ended")
        answers = []
        for question in questions:
            asked = len(last["thread"])
            web.post(f"/api/releases/{last['id']}/questions", json={"text": question}).raise_for_status()
            last = follow(lambda r, n=asked: len(r["thread"]) == n + 2 and not r["thread"][-1]["pending"])
            answers.append(last["thread"][-2:])
        room = web.get("/api/room").json()
    ended = next(i for i, f in enumerate(frames) if f["phase"] == "ended")
    keep = {k: last[k] for k in ("version", "title", "from_version", "started_at", "windows", "facts")}
    room = {k: room[k] for k in ("app", "releases", "watch_windows")}
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{version}.json"
    saved = {"room": room, "release": keep, "frames": frames[: ended + 1], "answers": answers}
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n")
    print(f"{last['outcome']}, {len(last['windows'])} checks, {len(frames)} frames, saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
