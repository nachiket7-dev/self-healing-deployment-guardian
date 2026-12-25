"""Seeded traffic. Request ids are a fixed sequence, so the plan is identical for any run."""

from __future__ import annotations

import asyncio
import time

import httpx


async def generate_traffic(client: httpx.AsyncClient, rate: dict[str, float], stop: asyncio.Event) -> int:
    """Send requests at rate["rps"] until stopped. `rate` is mutable so a scenario can shift traffic."""
    rid = 0
    pending: set[asyncio.Task] = set()
    next_at = time.perf_counter()

    async def one(i: int) -> None:
        try:
            await client.get("/work", params={"rid": i})
        except httpx.HTTPError:
            pass  # the router records failures itself

    while not stop.is_set():
        task = asyncio.create_task(one(rid))
        pending.add(task)
        task.add_done_callback(pending.discard)
        rid += 1
        next_at += 1.0 / max(rate["rps"], 0.001)
        await asyncio.sleep(max(0.0, next_at - time.perf_counter()))
    await asyncio.gather(*pending, return_exceptions=True)
    return rid
