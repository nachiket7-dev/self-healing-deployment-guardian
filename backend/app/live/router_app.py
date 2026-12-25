"""The router: forwards each request to the active version, records what happened, and exposes an
admin switch that refuses anything outside the sandbox."""

from __future__ import annotations

import time

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from ..domain.router import Router, SafetyViolation
from .collector import Collector, Sample


class RouteBody(BaseModel):
    version: str


def create_router_app(
    upstreams: dict[str, httpx.AsyncClient], collector: Collector
) -> tuple[FastAPI, Router]:
    app = FastAPI(title="router")
    router = Router("v1", targets=tuple(upstreams))

    @app.exception_handler(SafetyViolation)
    async def _unsafe(_: Request, exc: SafetyViolation) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.get("/work")
    async def work(rid: int = 0):
        version = router.active
        started = time.perf_counter()
        try:
            resp = await upstreams[version].get("/work", params={"rid": rid})
            status = resp.status_code
        except httpx.HTTPError:
            status = 502
        now = time.perf_counter()
        collector.record(Sample(now, version, status, (now - started) * 1000.0))
        return Response(status_code=status, headers={"x-served-by": version})

    @app.get("/admin/route")
    async def read_route():
        return {"active": router.active, "history": router.history}

    @app.put("/admin/route")
    async def set_route(body: RouteBody):
        router.switch(body.version)  # raises SafetyViolation (403) for anything but a sandbox version
        return {"active": router.active}

    return app, router
