"""Start a release on a running guardian and save what the page would have seen, moment by moment.

    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 "Why did only some books fail?"
    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.1 --keep

The page plays these files back when it runs without a guardian (`npm run dev:mock`). With --keep or --back the guardian
gets that answer when it asks whether to keep the version. A question after the version is asked once the release has
ended. Nothing in a recording is written by hand."""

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
THINK_S = 4  # before the guardian gets its answer, so that the open question is in the recording too


def main(base: str, version: str, *more: str) -> None:
    headers = {"X-Guardian-Key": read_keys("GUARDIAN_KEY")["GUARDIAN_KEY"]}
    questions = [m for m in more if not m.startswith("--")]
    keep = {"--keep": True, "--back": False}.get(next((m for m in more if m.startswith("--")), ""))
    frames: list[dict] = []
    asked_at: dict[int, float] = {}
    with httpx.Client(base_url=base, timeout=30, headers=headers) as web:

        def look() -> dict:
            """What the page shows besides the release itself."""
            room = web.get("/api/room").json()
            return {k: room[k] for k in ("app", "releases", "watch_windows")}

        def decide(release: dict) -> None:
            q = release["question"]
            if keep is None or not q or q["answered"]:
                return
            if time.monotonic() - asked_at.setdefault(q["id"], time.monotonic()) >= THINK_S:
                body = {"question": q["id"], "keep": keep}
                web.post(f"/api/releases/{release['id']}/decision", json=body)

        def follow(until) -> dict:
            """One frame each time something that shows has changed."""
            while True:
                release = web.get("/api/room").json()["release"]
                keys = list(release["facts"])
                frame = {k: release[k] for k in ("phase", "outcome", "serving", "question", "thread")}
                frame |= {"windows": len(release["windows"]), "facts": keys}
                if not frames or {k: v for k, v in frames[-1].items() if k != "at_s"} != frame:
                    frames.append({"at_s": round(time.monotonic() - t0, 1), **frame})
                if until(release):
                    return release
                decide(release)
                time.sleep(0.3)

        before, t0 = look(), time.monotonic()
        web.post("/api/releases", json={"version": version}).raise_for_status()
        last = follow(lambda r: r["phase"] == "ended")
        answers = []
        for question in questions:
            asked = len(last["thread"])
            web.post(f"/api/releases/{last['id']}/questions", json={"text": question}).raise_for_status()
            last = follow(lambda r, n=asked: len(r["thread"]) == n + 2 and not r["thread"][-1]["pending"])
            answers.append(last["thread"][-2:])
        after = look()
    ended = next(i for i, f in enumerate(frames) if f["phase"] == "ended")
    kept = ("version", "title", "from_version", "started_at", "check_s", "windows", "facts")
    release = {k: last[k] for k in kept}
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{last['from_version']}-{version}.json"
    saved = {"room": before, "after": after, "release": release, "frames": frames[: ended + 1], "answers": answers}
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n")
    print(f"{last['outcome']}, {len(last['windows'])} checks, {len(frames)} frames, saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
