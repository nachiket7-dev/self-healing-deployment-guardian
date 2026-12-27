"""Keeps past releases in a Postgres database, so that they outlive a restart of the guardian.

Without a database they are kept in memory only. A release never waits for it, and goes on if it fails."""

from __future__ import annotations

import asyncio
import json
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

LIMIT_S = 10  # a free database that slept answers within a second or two
TABLE = """
CREATE TABLE IF NOT EXISTS releases (
    id      bigint PRIMARY KEY, -- the moment it began, in milliseconds
    app     text NOT NULL,
    boot    text NOT NULL,      -- the start of the guardian that may change this row: always the latest one
    outcome text,
    slot    text,               -- where the version runs, if someone kept it
    shown   json NOT NULL       -- everything the page shows about it, in the same order
)"""


class StoreError(Exception):
    """The database did not do its work. The text is safe to show."""


@dataclass(frozen=True)
class Saved:
    id: int
    outcome: str | None
    slot: str | None
    shown: dict


class Store(Protocol):
    """Both calls end within a few seconds, if need be with a StoreError."""

    lasting: bool

    async def load(self, app: str, most: int) -> list[Saved]:
        """The newest releases of an app, newest first, and the last one that someone kept."""
        ...

    async def save(self, app: str, saved: Saved) -> None: ...


class Memory:
    """No database. What is saved here is gone after a restart."""

    lasting = False

    async def load(self, app: str, most: int) -> list[Saved]:
        return []

    async def save(self, app: str, saved: Saved) -> None: ...


class Postgres:
    lasting = True

    def __init__(self, address: str, boot: str):
        # What stands behind the question mark is for other programs. This driver would send the rest of it to the
        # server as settings, and it does not check the server's certificate unless it is told to.
        self._address, _, options = address.strip().partition("?")
        self._tls = False if "sslmode=disable" in options else _checked_tls()
        self._boot = boot

    async def load(self, app: str, most: int) -> list[Saved]:
        """Reads them and takes them over in one step: a guardian that is about to stop can no longer change them."""
        take = """UPDATE releases SET boot = $3
                  WHERE id IN (SELECT id FROM releases WHERE app = $1 ORDER BY id DESC LIMIT $2)
                     OR id = (SELECT max(id) FROM releases WHERE app = $1 AND outcome = 'kept')
                  RETURNING id, outcome, slot, shown"""

        async def work(db: Any) -> list:
            await db.execute(TABLE)
            return await db.fetch(take, app, most, self._boot)

        rows = await self._do(work)
        found = [Saved(r["id"], r["outcome"], r["slot"], json.loads(r["shown"])) for r in rows]
        return sorted(found, key=lambda s: s.id, reverse=True)

    async def save(self, app: str, saved: Saved) -> None:
        put = """INSERT INTO releases (id, app, boot, outcome, slot, shown) VALUES ($1, $2, $3, $4, $5, $6)
                 ON CONFLICT (id) DO UPDATE SET outcome = excluded.outcome, slot = excluded.slot, shown = excluded.shown
                 WHERE releases.boot = excluded.boot"""
        values = (saved.id, app, self._boot, saved.outcome, saved.slot, json.dumps(saved.shown))
        await self._do(lambda db: db.execute(put, *values))

    async def _do(self, work: Callable[[Any], Awaitable[Any]]) -> Any:
        """One connection for each piece of work. There are few, and a free database hangs up when it goes to sleep."""
        import asyncpg  # only a guardian with a database needs it

        try:
            async with asyncio.timeout(LIMIT_S):
                # The address may lead to a server that shares connections between many. A transaction stays on one of
                # them, and a prepared statement would not.
                db = await asyncpg.connect(self._address, ssl=self._tls, statement_cache_size=0)
                try:
                    async with db.transaction():
                        return await work(db)
                finally:
                    await db.close(timeout=2)
        except (
            asyncpg.PostgresError,
            asyncpg.InterfaceError,
            asyncpg.InternalClientError,
            OSError,
            ValueError,
        ) as err:
            # Only the kind of error: its text can hold the address of the database.
            raise StoreError(f"The database could not be used ({type(err).__name__}).") from None


def _checked_tls() -> ssl.SSLContext:
    import certifi  # comes with httpx; the certificates that a computer has itself are not always found

    return ssl.create_default_context(cafile=certifi.where())
