"""Which version runs where, and which one visitors get.

There are two places. One holds the version that visitors get, the other is free for the next release. When somebody
keeps a new version, the two trade their parts."""

from __future__ import annotations

import asyncio
import time

import httpx

from ..domain.router import RELEASE_VERSION, STABLE_VERSION, Router
from .slots import SLOTS, Slots

now = time.monotonic


class Closed(Exception):
    """Nobody can visit now, and waiting does not change that. The text says why."""


class Places:
    def __init__(self, slots: Slots, web: httpx.AsyncClient, serving: str, answer_within_s: float):
        self.slots, self.web, self.answer_within_s = slots, web, answer_within_s
        self.serving = serving  # the last good version: what visitors get when no release is going
        self.router = Router(STABLE_VERSION)
        self.slot = dict(zip((STABLE_VERSION, RELEASE_VERSION), SLOTS, strict=True))

    def url(self, role: str) -> str:
        return self.slots.urls[self.slot[role]]

    def keep(self, version: str) -> None:
        """The new version becomes the one that visitors get from now on, and that a later release goes back to.
        Its place, its name and the switch change together, so no visitor can land in between."""
        self.trade()
        self.serving = version
        self.router.switch(STABLE_VERSION)

    def trade(self) -> None:
        self.slot = dict(zip(self.slot, reversed(self.slot.values()), strict=True))

    async def visit(self, method: str, path: str) -> httpx.Response:
        """What a visitor gets: the answer of whichever version the router points at."""
        if not self.slots.urls:
            await self.slots.find()
        role, serving = self.router.active, self.serving  # both can change while the answer is on its way
        res = await self._pass_on(role, method, path)
        if role != STABLE_VERSION or res.headers.get("x-version", serving) == serving:
            return res
        # Another version runs there. That happens if a restart made the guardian forget what was kept. It may be the
        # broken one of the last release, so nobody gets it.
        free = self.slot[RELEASE_VERSION]
        if (other := await self.version_in(free)) is None:
            return httpx.Response(502)  # what Render says too while a place is asleep
        if other != self.serving:
            raise Closed(f"{self.serving} is not running right now. The next release puts it back first.")
        if self.slot[RELEASE_VERSION] == free:  # unless another visit has just done it
            self.trade()
        return await self._pass_on(self.router.active, method, path)

    async def _pass_on(self, role: str, method: str, path: str) -> httpx.Response:
        async with asyncio.timeout(self.answer_within_s):
            return await self.web.request(method, httpx.URL(self.url(role)).copy_with(path=path))

    async def version_in(self, slot: str, wait_s: float = 5) -> str | None:
        """Which version answers there right now. None while nothing does: a waking service answers 502."""
        try:
            async with asyncio.timeout(wait_s):
                res = await self.web.get(f"{self.slots.urls[slot]}/health")
            return str(res.json()["version"]) if res.status_code == 200 else None
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
            return None

    async def wake(self, limit_s: float) -> dict[str, str | None]:
        """Which version is in each place, once it answers. None for one that did not in time."""
        began = now()

        async def woken(slot: str) -> str | None:
            while (found := await self.version_in(slot)) is None and now() - began < limit_s:
                await asyncio.sleep(1)
            return found

        await self.slots.find()
        return dict(zip(SLOTS, await asyncio.gather(*map(woken, SLOTS)), strict=True))
