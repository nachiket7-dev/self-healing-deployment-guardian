"""A stand-in for Render, to rehearse the trials on a computer before any account exists.

It offers the few API calls the guardian uses and runs the real slot app as a process. Like Render, it keeps the old
version answering until the new one is healthy. It proves the scripts work. It says nothing about Render's speed.

    backend/.venv/bin/python trials/render/fake_render.py deploys broken never same"""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response

HERE = Path(__file__).parent
FIRST = int(
    os.getenv("FAKE_PORT", "8100")
)  # four ports from here; another number lets two rehearsals run at once
PORTS = {"guardian-slot-a": FIRST + 1, "guardian-slot-b": FIRST + 2}
current: dict[str, tuple[subprocess.Popen, int]] = {}
deploys: dict[str, str] = {}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def start(name: str, version: str, deploy_id: str) -> None:
    deploys[deploy_id] = "update_in_progress"
    port = free_port()
    command = [sys.executable, "-m", "uvicorn", "app:app", "--port", str(port), "--log-level", "error"]
    quiet = subprocess.DEVNULL
    proc = subprocess.Popen(command, cwd=HERE / "slot", env={**os.environ, "VERSION": version}, stderr=quiet)
    async with httpx.AsyncClient() as web:
        while deploys[deploy_id] != "canceled" and proc.poll() is None:
            with contextlib.suppress(httpx.HTTPError):
                if (await web.get(f"http://127.0.0.1:{port}/health")).status_code == 200:
                    old = current.get(name)
                    current[name] = (proc, port)
                    deploys[deploy_id] = "live"
                    if old:
                        old[0].terminate()
                    return
            await asyncio.sleep(0.1)
    if deploys[deploy_id] != "canceled":
        await asyncio.sleep(5)  # Render tries for a while before it gives up
        deploys[deploy_id] = "update_failed"
    proc.terminate()


api, tasks = FastAPI(), set()


@api.get("/services")
def services(name: str) -> list[dict]:
    url = f"http://127.0.0.1:{PORTS[name]}"
    return [{"service": {"id": name, "name": name, "serviceDetails": {"url": url}}}]


@api.post("/services/{name}/deploys")
async def deploy(name: str, body: dict) -> dict:
    deploy_id = secrets.token_hex(4)
    deploys[deploy_id] = "created"
    tasks.add(asyncio.create_task(start(name, body["imageUrl"].rsplit(":", 1)[1], deploy_id)))
    return {"id": deploy_id, "status": "created"}


@api.get("/services/{name}/deploys/{deploy_id}")
def look(name: str, deploy_id: str) -> dict:
    return {"id": deploy_id, "status": deploys[deploy_id]}


@api.post("/services/{name}/deploys/{deploy_id}/cancel")
def cancel(name: str, deploy_id: str) -> dict:
    deploys[deploy_id] = "canceled"
    return {"id": deploy_id, "status": "canceled"}


def front(name: str) -> FastAPI:
    """The public address of one slot: passes each request to whichever version is live there."""
    app, web = FastAPI(), httpx.AsyncClient(timeout=30)

    @app.get("/{path:path}")
    async def forward(path: str, request: Request) -> Response:
        try:
            res = await web.get(f"http://127.0.0.1:{current[name][1]}/{path}")
        except httpx.HTTPError:
            return Response(status_code=502)
        return Response(
            res.content, res.status_code, {"x-version": res.headers.get("x-version", "")}, "application/json"
        )

    return app


async def main() -> None:
    servers = [
        uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
        for app, port in [(api, FIRST), *((front(name), port) for name, port in PORTS.items())]
    ]
    serving = [asyncio.create_task(s.serve()) for s in servers]
    for name in PORTS:
        await start(name, "good-1", f"first-{name}")
    key = secrets.token_hex(8)
    path = f"{HERE / 'guardian'}{os.pathsep}{HERE.parents[1] / 'backend'}"
    fake = {
        "RENDER_API": f"http://127.0.0.1:{FIRST}",
        "RENDER_API_KEY": "none",
        "GUARDIAN_KEY": key,
        "PYTHONPATH": path,
    }
    env = {
        **os.environ,
        "TRIAL_SPEED": "10",
        "TRIAL_RESULTS": tempfile.gettempdir(),
        "TRIAL_SLOTS": " ".join(f"http://127.0.0.1:{port}" for port in PORTS.values()),
        **fake,
        "GUARDIAN_URL": f"http://127.0.0.1:{FIRST + 3}",
    }
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "service:api",
        "--port",
        str(FIRST + 3),
        "--log-level",
        "warning",
    ]
    guardian = subprocess.Popen(command, cwd=HERE / "guardian", env=env)
    try:
        await asyncio.sleep(2)
        runner = await asyncio.create_subprocess_exec(
            sys.executable, str(HERE / "run.py"), *sys.argv[1:], env=env
        )
        await runner.wait()
    finally:
        guardian.terminate()
        for proc, _ in current.values():
            proc.terminate()
        for s in servers:
            s.should_exit = True
        await asyncio.gather(*serving)


if __name__ == "__main__":
    asyncio.run(main())
