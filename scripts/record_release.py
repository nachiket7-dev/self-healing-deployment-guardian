"""Start a release on a running guardian and save what the page would have seen, moment by moment.

    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 "Why did only some books fail?"
    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.1 --keep
    backend/.venv/bin/python scripts/record_release.py http://127.0.0.1:8100 1.2 --yes --keep --rehearsal

The page plays these files to everyone who arrives, and answers with them when it runs without a guardian (`npm run
dev:mock`). With --keep or --back the guardian gets that answer when it asks whether to keep the version. A question
after the version is asked once the release has ended. With --yes what is suggested then is done, and the release that
follows is saved in a file of its own. With --no it is declined. --rehearsal is for a run that was not on the real
Render: it is kept apart, and only mock mode and the tests use it. Nothing in a recording is written by hand."""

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
THINK_S = 4  # before the guardian gets an answer, so that the open question is in the recording too
ONCE = "version title without after from_version started_at check_s windows facts decided".split()
EACH_TIME = "phase outcome serving question suggestion thread".split()


class Recording:
    """One release from its start to its end. `begin` starts it and answers with it."""

    def __init__(self, web: httpx.Client, begin):
        self.web, self.frames, self.answers = web, [], []
        self.before, self.t0 = self.around(), time.monotonic()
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
            self.frames.append({"at_s": round(time.monotonic() - self.t0, 1), **frame})

    def follow(self, keep: bool | None) -> None:
        asked_at: dict[int, float] = {}
        while True:
            self.look()
            if self.release["phase"] == "ended":
                return
            q = self.release["question"]
            if keep is not None and q and not q["answered"]:
                if time.monotonic() - asked_at.setdefault(q["id"], time.monotonic()) >= THINK_S:
                    self.post("decision", {"question": q["id"], "keep": keep})
            time.sleep(0.3)

    def post(self, what: str, body: dict) -> httpx.Response:
        return self.web.post(f"/api/releases/{self.release['id']}/{what}", json=body, timeout=60)

    def ask(self, question: str) -> None:
        """The answer comes back to the one who asked, and to nobody else."""
        asked = {"who": "you", "text": question, "kind": "question", "facts": []}
        self.answers.append([asked, self.post("questions", {"text": question}).raise_for_status().json()])

    def answer(self, accept: bool) -> httpx.Response:
        return self.post("suggestion", {"suggestion": self.release["suggestion"]["id"], "accept": accept})

    def save(self, folder: Path) -> None:
        r = self.release
        folder.mkdir(exist_ok=True)
        path = folder / f"{r['from_version']}-{r['version']}.json"
        saved = {"room": self.before, "after": self.around(), "release": {k: r[k] for k in ONCE}}
        saved |= {"frames": self.frames, "answers": self.answers}
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n")
        made = f"{r['outcome']}, {len(r['windows'])} checks, {len(self.frames)} frames"
        print(f"{r['version']}: {made}, saved {path.relative_to(ROOT)}")


def main(base: str, version: str, *more: str) -> None:
    headers = {"X-Guardian-Key": read_keys("GUARDIAN_KEY")["GUARDIAN_KEY"]}
    flags, questions = ({m for m in more if m.startswith("--")}, [m for m in more if not m.startswith("--")])
    keep = True if "--keep" in flags else False if "--back" in flags else None
    folder = OUT / "rehearsed" if "--rehearsal" in flags else OUT
    with httpx.Client(base_url=base, timeout=30, headers=headers) as web:
        first = Recording(web, lambda: web.post("/api/releases", json={"version": version}))
        first.follow(None if "--yes" in flags else keep)
        for question in questions:
            first.ask(question)
        then = None
        if flags & {"--yes", "--no"}:
            time.sleep(THINK_S)
            if "--yes" in flags:
                then = Recording(web, lambda: first.answer(True))
            else:
                first.answer(False).raise_for_status()
            first.look()
        first.save(folder)
        if then:
            then.follow(keep)
            then.save(folder)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
