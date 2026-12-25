"""v1, v2 and the router, each in a process of its own on a local port.

    python -m app.recorded.processes service [--slow-check] [--products N] [--warm]
    python -m app.recorded.processes router --v1 URL --v2 URL --timeout-ms N

Each one picks a free port on 127.0.0.1, prints it, and stops when its standard input closes. So they also
go away if the program that started them is killed.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from ..domain.policy import Window
from ..live.collector import Collector
from ..live.router_app import create_router_app
from .service import create_service

BACKEND = Path(__file__).resolve().parents[2]
START_TIMEOUT_S = 60.0
# A server must keep an idle connection longer than its clients do (httpx: 5 s). Otherwise it can close one just
# as a request is sent on it, and that shows up as a failure the service never had.
KEEP_ALIVE_S = 60


def client(url: str) -> httpx.AsyncClient:
    """No connection limit: a limit here would hide the queue in front of an overloaded service."""
    return httpx.AsyncClient(
        base_url=url, timeout=30.0, trust_env=False, limits=httpx.Limits(max_connections=None)
    )


class Clock(BaseModel):
    window_seconds: float


def create_recording_router(v1: str, v2: str, timeout_ms: float) -> FastAPI:
    """The same router as live mode, plus a way to read its windows from another process."""
    collector = Collector()
    app, router = create_router_app(
        {"v1": client(v1), "v2": client(v2)}, collector, request_timeout_ms=timeout_ms
    )
    started, seconds = 0.0, 1.0

    @app.put("/admin/windows")
    async def start_windows(body: Clock):
        nonlocal started, seconds
        started, seconds = time.perf_counter(), body.window_seconds
        return {"started": True}

    @app.get("/admin/windows/{index}")
    async def read_window(index: int) -> Window:
        return collector.close_window(index, started, seconds, router.active)

    return app


@contextmanager
def running(*args: str) -> Iterator[str]:
    """Start one of the processes above and give its address. It is gone when the block ends."""
    process = subprocess.Popen(
        [sys.executable, "-m", "app.recorded.processes", *args],
        cwd=BACKEND,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        port = process.stdout.readline().strip()
        if not port:
            raise RuntimeError(f"The {args[0]} process did not start.")
        url = f"http://127.0.0.1:{port}"
        _wait_until_up(url, process)
        yield url
    finally:
        process.kill()
        process.communicate()


def _wait_until_up(url: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline and process.poll() is None:
        try:
            httpx.get(f"{url}/openapi.json", trust_env=False)
            return
        except httpx.TransportError:
            time.sleep(0.05)
    raise RuntimeError("A process stopped, or did not answer in time, while starting.")


def _stop_with_parent() -> None:
    sys.stdin.read()  # returns when the parent closes it, or dies
    os._exit(0)


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.recorded.processes")
    sub = parser.add_subparsers(dest="role", required=True)
    p = sub.add_parser("service")
    p.add_argument("--slow-check", action="store_true")
    p.add_argument("--products", type=int, default=0)
    p.add_argument("--warm", action="store_true")
    p = sub.add_parser("router")
    p.add_argument("--v1", required=True)
    p.add_argument("--v2", required=True)
    p.add_argument("--timeout-ms", type=float, required=True)
    args = parser.parse_args()

    threading.Thread(target=_stop_with_parent, daemon=True).start()
    if args.role == "router":
        app = create_recording_router(args.v1, args.v2, args.timeout_ms)
    else:
        app = create_service(slow_check=args.slow_check, products=args.products, warm=args.warm)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    print(listener.getsockname()[1], flush=True)
    config = uvicorn.Config(app, log_level="error", access_log=False, timeout_keep_alive=KEEP_ALIVE_S)
    uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    main()
