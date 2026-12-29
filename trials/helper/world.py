"""Runs a release of a case on this computer: the real app as processes, and the real guardian that judges it.

Three things are not real. Two places on this computer stand in for Render, and each request gets the delay that it
usually has there. The rates service of another company is a small stand-in. And what goes wrong outside the release, in
an innocent case, is done here on purpose."""

from __future__ import annotations

import asyncio
import json
import os
import random
import socket
import sqlite3
import sys
import tempfile
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
import uvicorn
from app.domain.policy import PolicyConfig, ReleaseConfig
from app.online.flow import Releases
from app.online.record import Record
from app.online.slots import SLOTS
from cases import HERE, NEW, OLD, Case, build
from fastapi import FastAPI
from fastapi.responses import JSONResponse

NEW_PLACE = "b"  # a guardian that has just started puts every new version there
REVIEWS = 2_000_000  # stars that people gave the films of the cinema


class World:
    """One case with everything around it."""

    def __init__(self, case: Case, folder: Path, turn: int = 0, around: dict[str, str] | None = None):
        self.case, self.folder, self.app = case, folder, build(case)
        self.wrong: str | None = None  # what goes wrong outside the release right now
        self.dice = random.Random(f"{case.key} {turn}")
        self.ports: dict[str, int] = {}
        self.procs: dict[str, asyncio.subprocess.Process] = {}
        self.around = {"PATH": os.environ["PATH"], **(around or {})}

    async def __aenter__(self) -> World:
        if self.case.app == "cinema":
            self.around["DATABASE"] = str(make_database(self.folder / "cinema.db"))
        if self.case.app == "parcels":
            port = free_port()
            self.around["RATES_URL"] = f"http://127.0.0.1:{port}"
            self.rates = uvicorn.Server(uvicorn.Config(self._rates_service(), port=port, log_level="error"))
            self.rates_runs = asyncio.create_task(self.rates.serve())
        return self

    async def __aexit__(self, *_) -> None:
        for proc in self.procs.values():
            with suppress(ProcessLookupError):
                proc.kill()
        if self.case.app == "parcels":
            self.rates.should_exit = True
            await self.rates_runs

    async def go_wrong(self) -> None:
        """What happens outside the release in an innocent case."""
        outside = self.case.outside
        await asyncio.sleep(0 if outside.at_once else outside.after_s)
        database = self.around.get("DATABASE")
        self.wrong = outside.what
        if self.wrong == "database locked":
            other = sqlite3.connect(database, timeout=10, isolation_level=None)
            other.execute("BEGIN EXCLUSIVE")
        elif self.wrong == "prices missing":
            change(database, "UPDATE films SET usual = price, price = NULL WHERE id IN (2, 5, 8)")
        await asyncio.sleep(outside.lasts_s)
        if self.wrong == "database locked":
            other.execute("ROLLBACK")
        elif self.wrong == "prices missing":
            change(database, "UPDATE films SET price = usual WHERE price IS NULL")
        self.wrong = None

    def _rates_service(self) -> FastAPI:
        service = FastAPI()

        @service.get("/rates/{country}")
        async def rate(country: str) -> JSONResponse:
            await asyncio.sleep(self.dice.uniform(0.02, 0.04))
            if self.wrong == "rates service down":
                return JSONResponse({"error": "down for maintenance"}, 503)
            if self.wrong == "rates service slow":
                await asyncio.sleep(3)
            return JSONResponse({"country": country, "start": "3.90", "each_kg": "1.25"})

        return service

    def extra_s(self, slot: str) -> float:
        """How long a request is on its way: 20 to 50 ms, as on Render, and more if a place is in trouble."""
        slow = self.wrong == "both places slow" or (self.wrong == "place slow" and slot == NEW_PLACE)
        return 0.018 + self.dice.expovariate(1 / 0.006) + (self.dice.uniform(0.25, 0.9) if slow else 0)


class Way(httpx.AsyncBaseTransport):
    """The way from the guardian to the two places."""

    def __init__(self, world: World):
        # On Render a server in between keeps the connections. An app that fails closes its own after each failure, and
        # without that server the next request would run into it.
        limits = httpx.Limits(max_keepalive_connections=0)
        self.world, self.inner = world, httpx.AsyncHTTPTransport(limits=limits)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        world, slot = self.world, request.url.host
        await asyncio.sleep(world.extra_s(slot))
        if slot not in world.ports or (world.wrong == "place down" and slot == NEW_PLACE):
            return httpx.Response(502)  # what Render says while nothing runs there
        if world.wrong == "place unreachable" and slot == NEW_PLACE and world.dice.random() < 0.35:
            raise httpx.ConnectError("no connection", request=request)
        request.url = request.url.copy_with(host="127.0.0.1", port=world.ports[slot])
        return await self.inner.handle_async_request(request)


class LocalSlots:
    """The two places. A version is a process, and people get the new one as soon as it says that it is healthy."""

    def __init__(self, world: World):
        self.world, self.urls = world, {slot: f"http://{slot}" for slot in SLOTS}
        self.states: dict[str, str] = {}
        self.lines: dict[str, list[str]] = {slot: [] for slot in SLOTS}
        self._tasks: set[asyncio.Task] = set()

    async def find(self) -> None: ...

    async def deploy(self, slot: str, version: str) -> str:
        number = f"{slot}-{version}-{len(self.states)}"
        self.states[number], self.lines[slot] = "update_in_progress", []
        task = asyncio.create_task(self.start(slot, version, number))
        self._tasks.add(task)
        return number

    async def start(self, slot: str, version: str, number: str) -> None:
        world, port = self.world, free_port()
        folder = world.folder / number
        folder.mkdir()
        for name, text in world.app.files(version).items():
            (folder / name).write_text(text)
        proc = await asyncio.create_subprocess_exec(
            *(sys.executable, "-m", "uvicorn", "app:app", "--port", str(port), "--no-access-log"),
            cwd=folder,
            env=world.around | {"VERSION": version},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        reading = asyncio.create_task(self._listen(slot, proc))
        self._tasks.add(reading)
        async with httpx.AsyncClient() as web:
            while proc.returncode is None:
                with suppress(httpx.HTTPError):
                    if (await web.get(f"http://127.0.0.1:{port}/health")).status_code == 200:
                        before = world.procs.get(slot)
                        world.procs[slot], world.ports[slot], self.states[number] = proc, port, "live"
                        if before:
                            before.kill()
                        return
                await asyncio.sleep(0.1)
        await reading
        self.states[number] = "update_failed"

    async def _listen(self, slot: str, proc: asyncio.subprocess.Process) -> None:
        async for line in proc.stdout:
            self.lines[slot].append(line.decode().rstrip("\n"))

    async def status(self, slot: str, number: str) -> str:
        return self.states[number]

    async def cancel(self, slot: str, number: str) -> None: ...

    async def printed(self, slot: str, since: datetime) -> list[str]:
        return self.lines[slot]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def change(database: str, query: str) -> None:
    db = sqlite3.connect(database, timeout=10)
    with db:
        db.execute(query)
    db.close()


def make_database(path: Path) -> Path:
    """The films, and the stars that people gave them. Nobody made an index for the stars."""
    films, dice = json.loads((HERE / "apps/cinema/films.json").read_text()), random.Random(1)
    db = sqlite3.connect(path)
    db.execute(
        "PRAGMA journal_mode = WAL"
    )  # so that somebody who reads much does not keep others from selling
    with db:
        db.execute(
            "CREATE TABLE films (id INTEGER PRIMARY KEY, title, starts, minutes, price, usual, sold DEFAULT 0)"
        )
        db.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, film_id, seats)")
        db.execute("CREATE TABLE reviews (film_id, stars)")
        db.executemany(
            "INSERT INTO films (id, title, starts, minutes, price) VALUES (:id, :title, :starts, :minutes, :price)",
            films,
        )
        db.executemany(
            "INSERT INTO reviews VALUES (?, ?)",
            ((dice.randint(1, 10), dice.randint(1, 5)) for _ in range(REVIEWS)),
        )
    db.close()
    return path


async def release(
    case: Case,
    version: str = NEW,
    seconds: float = 5.0,
    watch: int = 24,
    quiet: bool = False,
    turn: int = 0,
    around: dict[str, str] | None = None,
    explain: Callable[[Record], Awaitable[None]] | None = None,
) -> Record:
    """Releases one version of the case from start to end. `quiet` leaves out what goes wrong outside of it, and
    another `turn` gives the requests other delays. `around` are values that the app finds where it runs."""
    cfg, steps = PolicyConfig(window_seconds=seconds), ReleaseConfig(watch_windows=watch, decide_windows=1)
    with tempfile.TemporaryDirectory(prefix=f"{case.key}-") as folder:
        async with World(case, Path(folder), turn, around) as world:
            slots, web = LocalSlots(world), httpx.AsyncClient(transport=Way(world), timeout=30)
            for slot in SLOTS:
                await slots.start(slot, OLD, f"{slot}-first")
            releases = Releases(world.app, slots, web, cfg, replace(steps, log_timeout_s=5), explain)
            await releases.load()
            r, trouble = releases.start(version), None
            while releases.busy:
                begins = case.outside and r.phase == ("deploying" if case.outside.at_once else "watching")
                if begins and not quiet and trouble is None:
                    trouble = asyncio.create_task(world.go_wrong())
                await asyncio.sleep(0.05)
            await releases.close()
            if trouble:
                trouble.cancel()
            await web.aclose()
    return r


def today() -> str:
    return datetime.now(UTC).date().isoformat()
