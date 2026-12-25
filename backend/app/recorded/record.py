"""Records a release of the real service: traffic goes in, and one line per window comes out.

The plans below were written before the first recording was made, and were not changed to improve a result.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from ..domain.guardian import Decision
from ..domain.policy import PolicyConfig, Window
from ..live.harness import watch
from ..live.traffic import generate_traffic
from .processes import client, running
from .replay import Recording

RELEASE = 5  # v2 is released at the start of this window
_NORMAL, _PEAK = 30.0, 90.0  # requests a second
# Normal traffic, a climb to the peak, the peak, and back to normal.
_BUSY_HOUR = (*[_NORMAL] * 8, 50.0, 70.0, *[_PEAK] * 8, 70.0, 50.0, *[_NORMAL] * 4)


@dataclass(frozen=True)
class Plan:
    name: str
    title: str
    about: str
    v1: tuple[str, ...]  # options for the service process
    v2: tuple[str, ...]
    rates: tuple[float, ...]  # requests a second, one value per window
    fault_start: str
    should_end: str
    guarded: bool = True


_OVERLOAD = (
    "v2 checks an order by comparing every line with all the lines before it. It keeps up at 30 requests a "
    "second and not at 90. Traffic starts to climb at 40 s. When v2 stopped keeping up is not known exactly."
)


def _cold(name: str, title: str, products: int) -> Plan:
    about = (
        f"v2 is fine, but it is released at a busy time with an empty cache, and has {products} prices to work out. "
        "The guardian only watched, to see whether v2 gets over it by itself."
    )
    warm = ("--products", str(products), "--warm")
    return Plan(name, title, about, warm, warm[:2], (_PEAK,) * 20, "at release", "dismissed", False)


PLANS: dict[str, Plan] = {
    p.name: p
    for p in (
        Plan(
            "healthy_release",
            "Healthy release",
            "v2 is as quick as v1. Traffic triples and goes back to normal.",
            (),
            (),
            _BUSY_HOUR,
            "none",
            "none",
        ),
        Plan("overload", "Overload", _OVERLOAD, (), ("--slow-check",), _BUSY_HOUR, "unknown", "resolved"),
        Plan(
            "overload_unattended",
            "Overload, nobody acting",
            f"{_OVERLOAD} The guardian only watched, to see what happens without it.",
            (),
            ("--slow-check",),
            _BUSY_HOUR,
            "unknown",
            "resolved",
            False,
        ),
        _cold("cold_cache", "Cold cache", 250),
        _cold("cold_cache_large", "Cold cache, twice the size", 500),
    )
}


async def record(
    plan: Plan, cfg: PolicyConfig | None = None, on_window: Callable[[Decision], None] = lambda d: None
) -> tuple[Recording, list[Decision]]:
    """Run the plan in real time. Gives the recording, and what the guardian decided while it was made."""
    cfg = cfg or PolicyConfig()
    with (
        running("service", *plan.v1) as v1,
        running("service", *plan.v2) as v2,
        running("router", "--v1", v1, "--v2", v2, "--timeout-ms", f"{cfg.request_timeout_ms:g}") as router,
    ):
        decisions = [d async for d in _drive(plan, cfg, router, on_window)]
    start = f"{RELEASE * cfg.window_seconds:g}" if plan.fault_start == "at release" else plan.fault_start
    today = date.today()
    recording = Recording(
        name=plan.name,
        title=plan.title,
        about=plan.about,
        made=f"{today.day} {today:%B %Y}, on one computer, with every service in its own process",
        window_seconds=cfg.window_seconds,
        fault_start=start,
        should_end=plan.should_end,
        windows=tuple(d.window for d in decisions),
    )
    return recording, decisions


async def _drive(plan: Plan, cfg: PolicyConfig, router: str, on_window: Callable[[Decision], None]):
    rate = {"rps": plan.rates[0]}
    stop = asyncio.Event()
    async with client(router) as admin, client(router) as users:

        async def switch(version: str) -> None:
            (await admin.put("/admin/route", json={"version": version})).raise_for_status()

        async def prepare(idx: int) -> None:
            rate["rps"] = plan.rates[idx]

        async def read(idx: int) -> Window:
            reply = await admin.get(f"/admin/windows/{idx}")
            reply.raise_for_status()
            return Window(**reply.json())

        (await admin.put("/admin/windows", json={"window_seconds": cfg.window_seconds})).raise_for_status()
        t0 = time.perf_counter()
        traffic = asyncio.create_task(generate_traffic(users, rate, stop))
        try:
            async for _, d in watch(
                cfg,
                len(plan.rates),
                RELEASE,
                t0=t0,
                prepare=prepare,
                read=read,
                switch=switch,
                act=plan.guarded,
            ):
                on_window(d)
                yield d
        finally:
            stop.set()
            await traffic
