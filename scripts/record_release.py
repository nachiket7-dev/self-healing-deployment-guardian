"""Start a release on a running guardian and save what the page would have seen, moment by moment.

    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 "Why did only some books fail?"
    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.1 --keep
    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 --yes --keep --rehearsal
    backend/.venv/bin/python scripts/record_release.py https://guardian-trial.onrender.com --watch "Why did it not start?"

The page plays these files to everyone who arrives, and answers with them when it runs without a guardian (`npm run
dev:mock`). With --keep or --back the guardian gets that answer when it asks whether to keep the version. A question
after the version is asked once the release has ended. With --yes what is suggested then is done, and the release that
follows is saved in a file of its own. Questions about that one come after --then. With --no it is declined. --watch
starts and answers nothing: it waits until somebody starts a release on the page, and records that one and what follows
from it. --rehearsal is for a run that was not on the real Render: it is kept apart, and only mock mode and the tests use
it. Nothing in a recording is written by hand."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trials"))

import httpx  # noqa: E402
from keys import read_keys  # noqa: E402

OUT = ROOT / "frontend/src/lib/recordings"
LOOK_S = 0.5
THINK_S = 4  # before the guardian gets an answer, so that the open question is in the recording too
WAIT_S = 600  # for somebody to start or to answer. Every look keeps the free servers awake, so not for ever
ONCE = "version title without after from_version started_at check_s windows facts decided blamed".split()
EACH_TIME = "phase outcome serving question suggestion thread".split()


class Recording:
    """One release from its start to its end. `begin` starts it, or waits until somebody does, and answers with it."""

    def __init__(self, web: httpx.Client, begin: Callable[[], httpx.Response]):
        self.web, self.frames, self.answers = web, [], []
        self.before = self.around()
        self.release = begin().raise_for_status().json()

    def around(self) -> dict:
        """What the page shows besides the release itself."""
        room = self.web.get("/api/room").json()
        return {k: room[k] for k in ("app", "releases", "watch_windows")}

    def look(self) -> None:
        """One frame each time something that shows has changed."""
        self.release = r = self.web.get(f"/api/releases/{self.release['id']}").json()
        frame = {k: r[k] for k in EACH_TIME}
        frame |= {"windows": len(r["windows"]), "decided": len(r["decided"]), "facts": list(r["facts"])}
        if not self.frames or {k: v for k, v in self.frames[-1].items() if k != "at_s"} != frame:
            seconds = time.time() - r["id"] / 1000  # its number is the moment it began
            self.frames.append({"at_s": max(round(seconds, 1), 0.0), **frame})

    def follow(self, keep: bool | None) -> None:
        asked_at: dict[int, float] = {}
        while True:
            self.look()
            if self.release["phase"] == "ended":
                time.sleep(1.5)  # the room is worked out once a second, and may still show the moment before
                self.after = self.around()
                return
            q = self.release["question"]
            if keep is not None and q and not q["answered"]:
                if time.monotonic() - asked_at.setdefault(q["id"], time.monotonic()) >= THINK_S:
                    self.post("decision", {"question": q["id"], "keep": keep})
            time.sleep(LOOK_S)

    def post(self, what: str, body: dict) -> httpx.Response:
        return self.web.post(f"/api/releases/{self.release['id']}/{what}", json=body, timeout=60)

    def ask(self, question: str) -> None:
        """The answer comes back to the one who asked, and to nobody else."""
        asked = {"who": "you", "text": question, "kind": "question", "facts": []}
        self.answers.append([asked, self.post("questions", {"text": question}).raise_for_status().json()])

    def answer(self, accept: bool) -> httpx.Response:
        return self.post("suggestion", {"suggestion": self.release["suggestion"]["id"], "accept": accept})

    def answered(self) -> int | None:
        """Waits until somebody has answered what was suggested, and says which release that led to, if it did."""
        print("asked everything, waiting for an answer to the suggestion, if there is one", flush=True)
        until = time.monotonic() + WAIT_S
        while (s := self.release["suggestion"]) and not s["answer"] and time.monotonic() < until:
            time.sleep(LOOK_S)
            self.look()
        return s and s["led_to"]

    def save(self, folder: Path) -> None:
        r = self.release
        folder.mkdir(exist_ok=True)
        path = folder / f"{r['from_version']}-{r['version']}.json"
        saved = {"room": self.before, "after": self.after, "release": {k: r[k] for k in ONCE}}
        saved |= {"frames": self.frames, "answers": self.answers}
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n")
        made = f"{r['outcome']}, {len(r['windows'])} checks, {len(self.frames)} frames"
        print(f"{r['version']}: {made}, saved {path.relative_to(ROOT)}")


def by_somebody(web: httpx.Client) -> httpx.Response:
    """The next release that somebody starts."""
    print("waiting for a release", flush=True)
    until = time.monotonic() + WAIT_S
    while (r := web.get("/api/room").json()["release"]) is None or r["phase"] == "ended":
        if time.monotonic() > until:
            sys.exit(f"Nobody started a release within {WAIT_S // 60} minutes.")
        time.sleep(0.1)  # its first moments are over quickly
    return web.get(f"/api/releases/{r['id']}")


def main(base: str, *more: str) -> None:
    flags = {m for m in more if m.startswith("--")}
    cut = more.index("--then") if "--then" in more else len(more)
    words, later = ([m for m in part if not m.startswith("--")] for part in (more[:cut], more[cut:]))
    watch = "--watch" in flags
    version, questions = (None, words) if watch else (words[0], words[1:])
    headers = {} if watch else {"X-Guardian-Key": read_keys("GUARDIAN_KEY")["GUARDIAN_KEY"]}
    keep = True if "--keep" in flags else False if "--back" in flags else None
    folder = OUT / "rehearsed" if "--rehearsal" in flags else OUT
    with httpx.Client(base_url=base, timeout=30, headers=headers) as web:
        start = by_somebody if watch else lambda web: web.post("/api/releases", json={"version": version})
        first = Recording(web, lambda: start(web))
        first.follow(None if "--yes" in flags else keep)
        for question in questions:
            first.ask(question)
        then = None
        if watch and (number := first.answered()):
            then = Recording(web, lambda: web.get(f"/api/releases/{number}"))
        elif flags & {"--yes", "--no"}:
            time.sleep(THINK_S)
            if "--yes" in flags:
                then = Recording(web, lambda: first.answer(True))
            else:
                first.answer(False).raise_for_status()
            first.look()
        first.save(folder)
        if then:
            then.follow(keep)
            for question in later:
                then.ask(question)
            then.save(folder)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
