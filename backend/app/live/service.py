"""The demo service. The same code runs as v1 and v2; faults are flags set over an admin endpoint."""

from __future__ import annotations

import asyncio
import math
import random

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class Faults(BaseModel):
    extra_latency_ms: float = 0.0
    error_rate: float = 0.0


def create_demo_service(
    version: str,
    seed: int,
    *,
    time_scale: float = 1.0,
    base_latency_ms: float = 90.0,
    base_error_rate: float = 0.004,
) -> FastAPI:
    """Latency and errors for request `rid` come from a generator seeded by (seed, version, rid), so
    the same seed gives the same per-request behaviour whatever the timing."""
    app = FastAPI(title=f"demo-service {version}")
    faults = Faults()

    @app.get("/work")
    async def work(rid: int = 0):
        rng = random.Random(f"{seed}:{version}:{rid}")
        latency_ms = rng.lognormvariate(math.log(base_latency_ms), 0.35) + faults.extra_latency_ms
        await asyncio.sleep(latency_ms * time_scale / 1000.0)
        if rng.random() < base_error_rate + faults.error_rate:
            return JSONResponse({"version": version, "error": "injected fault"}, status_code=500)
        return {"version": version}

    @app.get("/health")
    async def health():
        return {"version": version, "status": "ok"}

    @app.get("/admin/faults", response_model=Faults)
    async def read_faults():
        return faults

    @app.put("/admin/faults", response_model=Faults)
    async def set_faults(body: Faults):
        faults.extra_latency_ms = body.extra_latency_ms
        faults.error_rate = body.error_rate
        return faults

    return app
