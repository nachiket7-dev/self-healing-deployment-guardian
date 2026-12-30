"""How a question gets to the real AI, and how its answer is kept.

A few questions go out at once. An answer is written down as soon as it is there, and the first one counts. When the free
AI has reached its limit for the day, or this script its own, the rest is left for later."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
from app.online.helper import Model
from keys import read_keys

AT_ONCE = 4


class UsedUp(Exception):
    """The free AI has reached its limit for today."""


class Line:
    """One question on its way. It keeps what the AI wrote and what that cost. An answer can take two questions."""

    def __init__(self, web: httpx.AsyncClient):
        self.web, self.units, self.wrote = web, 0.0, []

    async def post(self, url: str, **more) -> httpx.Response:
        res = await self.web.post(url, **more)
        if res.status_code == 429:
            raise UsedUp
        if res.is_success:
            result = res.json()["result"]
            self.units = round(self.units + result["usage"]["neurons"], 1)
            new = "choices" in result
            self.wrote.append(result["choices"][0]["message"]["content"] if new else result["response"])
        return res


class Again:
    """Says what the AI once wrote, without asking it."""

    def __init__(self, wrote: list[str]):
        self.wrote = list(wrote)

    async def post(self, url: str, **more) -> httpx.Response:
        if not self.wrote:
            raise httpx.ConnectError("there was no answer")
        return httpx.Response(200, json={"result": {"response": self.wrote[0]}})


class Answers:
    """The answers of a measurement, one in each line of a file."""

    def __init__(self, path: Path):
        self.path = path

    def rows(self) -> dict[tuple[str, str], dict]:
        lines = self.path.read_text().splitlines() if self.path.exists() else []
        return {(row["way"], row["case"]): row for row in map(json.loads, lines)}

    def add(self, row: dict) -> None:
        with self.path.open("a") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


Ask = Callable[[str, str, Model], Awaitable[dict]]  # the way and the case, and what came of it


async def ask_all(todo: list[tuple[str, str]], ask: Ask, kept: Answers, at_most: float) -> float:
    """Asks these questions, and gives back how many units that took."""
    names = read_keys("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")
    gate, spent = asyncio.Semaphore(AT_ONCE), 0.0
    async with httpx.AsyncClient(timeout=60) as web:

        async def one(way: str, key: str) -> str:
            nonlocal spent
            async with gate:
                if spent >= at_most:
                    return "left"
                line, t = Line(web), time.monotonic()
                model = Model(names["CLOUDFLARE_ACCOUNT_ID"], names["CLOUDFLARE_API_TOKEN"], line)
                try:
                    got = await ask(way, key, model)
                except UsedUp:
                    return "used up"
                finally:
                    spent += line.units
                row = {
                    "way": way,
                    "case": key,
                    "seconds": round(time.monotonic() - t, 1),
                    "units": line.units,
                }
                at = datetime.now(UTC).isoformat(timespec="seconds")
                kept.add({**row, "at": at, **got, "wrote": line.wrote})
                return "done"

        ended = await asyncio.gather(*(one(*q) for q in todo))
    print(f"{ended.count('done')} answers for {spent:.0f} units")
    if "used up" in ended:
        print("The free AI has reached its limit for today.")
    if left := len(ended) - ended.count("done"):
        print(f"{left} questions are left for later.")
    return spent
