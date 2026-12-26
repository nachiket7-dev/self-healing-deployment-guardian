"""Stand-ins for the tests of real releases: Render as two boxes in memory, running the real bookshop."""

from __future__ import annotations

import os
import runpy
import sys
import tempfile
from dataclasses import replace
from functools import cache
from pathlib import Path

import httpx

from app.domain.policy import PolicyConfig, ReleaseConfig
from app.online.catalog import load
from app.online.slots import SLOTS

SHOP = load("bookshop")
FAST = replace(
    PolicyConfig(), window_seconds=0.2
)  # only the clock is shorter; every limit stays the real one
STEPS = ReleaseConfig(watch_windows=8, wake_timeout_s=2, deploy_timeout_s=2, helper_timeout_s=0.5)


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

    def web(self) -> httpx.AsyncClient:
        async def answer(scope, receive, send) -> None:
            slot = scope["server"][0][-1]
            version = self.running[slot]
            app = self.instead.get(slot) or (shop(version) if version else gone)
            await app(scope, receive, send)

        return httpx.AsyncClient(transport=httpx.ASGITransport(app=answer, raise_app_exceptions=False))


class FakeModel:
    """Says what a test tells it to, and keeps what it was shown."""

    def __init__(self, **reply):
        self.reply = {"suspect": "c1", "facts": ["c1", "l1"], "text": "Some books have no subtitle."} | reply
        self.shown: list[str] = []

    async def explain(self, r, finding, limit_s):
        from app.online.helper.model import story

        self.shown.append(story(r))
        return self.reply

    async def answer(self, r, question, limit_s):
        self.shown.append(question)
        return self.reply
