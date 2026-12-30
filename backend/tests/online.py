"""Stand-ins for the tests of real releases: Render as two boxes in memory, running the real bookshop."""

from __future__ import annotations

import asyncio
import json
import os
import runpy
import sys
import tempfile
from dataclasses import asdict, replace
from functools import cache
from pathlib import Path

import httpx

from app.domain.policy import PolicyConfig, ReleaseConfig
from app.online.catalog import load
from app.online.flow import Releases
from app.online.helper import Helper
from app.online.helper.reading import story
from app.online.slots import SLOTS
from app.online.store import Saved

SHOP = load("bookshop")
# Only the clock is faster; every limit stays the real one. So let one release run at a time: two are a lot of work for a
# slow computer, and then the old version looks slow too.
FAST = replace(PolicyConfig(), window_seconds=0.2)
STEPS = ReleaseConfig(
    watch_windows=8,
    decide_windows=5,
    wake_timeout_s=2,
    deploy_timeout_s=2,
    log_timeout_s=0.3,
    helper_timeout_s=0.5,
    room_s=0.02,
)
# What 1.3 prints on Render, shortened. test_online_crash.py checks that the real one says the same.
CRASH = """Traceback (most recent call last):
  File "/usr/local/bin/uvicorn", line 8, in <module>
    sys.exit(main())
  File "/usr/local/lib/python3.12/importlib/__init__.py", line 90, in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
  File "/srv/app.py", line 11, in <module>
    from checkout import thank_you
  File "/srv/checkout.py", line 3, in <module>
    from books import DISCOUNT_CODE
ImportError: cannot import name 'DISCOUNT_CODE' from 'books' (/srv/books.py)""".splitlines()


@cache
def shop(version: str):
    """The real app, put together the way its image is, without starting a process."""
    with tempfile.TemporaryDirectory() as folder:
        files = SHOP.files(version)
        for name, text in files.items():
            Path(folder, name).write_text(text)
        names = [Path(n).stem for n in files]
        hidden = {n: sys.modules.pop(n) for n in names if n in sys.modules}
        sys.path.insert(0, folder)
        os.environ["VERSION"] = version
        try:
            return runpy.run_path(str(Path(folder, "app.py")))["app"]
        finally:
            sys.path.remove(folder)
            del os.environ["VERSION"]
            for n in names:
                sys.modules.pop(n, None)
            sys.modules.update(hidden)


def rewrite(monkeypatch, version: str, file: str, text: str) -> None:
    """Another text in one file of a version, for one test. What was worked out from the old one is forgotten."""
    monkeypatch.setitem(SHOP._files, version, SHOP.files(version) | {file: text})
    for known in ("_sources", "_made", "_meets", "_wrote"):
        monkeypatch.setattr(SHOP, known, {})


async def gone(scope, receive, send) -> None:
    """What Render answers while a service sleeps or restarts."""
    await httpx_response(send, 502)


async def httpx_response(send, status: int) -> None:
    await send({"type": "http.response.start", "status": status, "headers": []})
    await send({"type": "http.response.body", "body": b""})


class FakeSlots:
    """Two places. A deploy is live a moment later, unless the version is in `never`."""

    def __init__(self, a: str | None = "1.0", b: str | None = "1.0", never: tuple[str, ...] = ()):
        self.urls = {slot: f"http://slot-{slot}" for slot in SLOTS}
        self.running = {"a": a, "b": b}
        self.never = never
        self.deployed: list[tuple[str, str]] = []
        self.cancelled: list[str] = []
        self.instead: dict[str, object] = {}  # another app in a place, for trouble that no version has
        self.words: list[str] = []  # what a version printed before it stopped

    async def find(self) -> None: ...

    async def deploy(self, slot: str, version: str) -> str:
        self.deployed.append((slot, version))
        if version not in self.never:
            self.running[slot] = version
        return f"{slot}:{version}"

    async def status(self, slot: str, deploy_id: str) -> str:
        return "update_failed" if deploy_id.split(":")[1] in self.never else "live"

    async def cancel(self, slot: str, deploy_id: str) -> None:
        self.cancelled.append(deploy_id)

    async def printed(self, slot: str, since) -> list[str]:
        return self.words

    def web(self) -> httpx.AsyncClient:
        async def answer(scope, receive, send) -> None:
            slot = scope["server"][0][-1]
            version = self.running[slot]
            app = self.instead.get(slot) or (shop(version) if version else gone)
            await app(scope, receive, send)

        return httpx.AsyncClient(transport=httpx.ASGITransport(app=answer, raise_app_exceptions=False))


class FakeModel:
    """Says what a test tells it to, and keeps what it was shown."""

    def __init__(self, *more, **reply):
        """`more` are the replies to the questions after the first one."""
        first = {
            "suspect": "c1",
            "asks": "know",
            "facts": ["c1", "l1"],
            "text": "Some books have no subtitle.",
            "edits": [],
        } | reply
        self.replies = [first, *(first | other for other in more)]
        self.shown: list[str] = []

    def _next(self) -> dict:
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]

    async def explain(self, r, finding, limit_s):
        self.shown.append(story(r))
        return self._next()

    async def answer(self, r, question, limit_s, tried=""):
        self.shown.append(question + tried)
        return self._next()


class Shelf:
    """A database in memory that outlives a guardian. It keeps text, as a real one does."""

    lasting = True

    def __init__(self):
        self.rows: dict[int, str] = {}

    async def load(self, app, most):
        found = [Saved(**json.loads(row)) for _, row in sorted(self.rows.items(), reverse=True)]
        kept = [s for s in found if s.outcome == "kept"][:1]
        return found[:most] + [s for s in kept if s not in found[:most]]

    async def save(self, app, saved):
        self.rows[saved.id] = json.dumps(asdict(saved))


async def guardian(slots, store=None, cfg=FAST, steps=STEPS) -> Releases:
    """A guardian that has just started."""
    releases = Releases(SHOP, slots, slots.web(), cfg, steps, Helper(FakeModel(), steps).explain, store)
    await releases.load()
    return releases


async def follow(releases, record, meanwhile=None):
    """Wait for the end of a release. `meanwhile(releases, record)` is called again and again while it goes."""
    async with asyncio.timeout(20):
        while releases.busy:
            if meanwhile:
                await meanwhile(releases, record)
            await asyncio.sleep(0.01)
    return record


def run(version, slots=None, meanwhile=None, cfg=FAST, steps=STEPS):
    async def go():
        releases = await guardian(slots or FakeSlots(), cfg=cfg, steps=steps)
        record = await follow(releases, releases.start(version), meanwhile)
        await releases.close()
        return releases, record

    return asyncio.run(go())


@cache
def usual(version):
    """The same release without anything special, for tests that only look at how it went."""
    return run(version)


async def keep(releases, record):
    if record.question and record.question.keep is None:
        releases.decide(record.id, record.question.id, True)


def said(record, kind=None):
    return [e.text for e in record.thread if kind in (None, e.kind)]
