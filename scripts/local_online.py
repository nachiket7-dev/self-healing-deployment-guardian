"""The online guardian on your own computer, with a stand-in for Render. No account is needed.

    backend/.venv/bin/python scripts/local_online.py            # then: cd frontend && npm run dev, and open /release
    backend/.venv/bin/python scripts/local_online.py --asleep   # both places sleep first, like on Render

It offers the few Render calls that the guardian uses, and runs the real bookshop as processes. The key for starting a
release is GUARDIAN_KEY from your .env file. If the Cloudflare values are there too, the real AI answers."""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "trials")]

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, Request, Response  # noqa: E402
from keys import load as load_keys  # noqa: E402

from app.online.catalog import load  # noqa: E402
from app.online.server import asker, from_env  # noqa: E402

FIRST = int(os.getenv("PORT", "8100"))  # the guardian; Render's stand-in and the two places take the next three
RENDER, PORTS = FIRST + 1, {"guardian-slot-a": FIRST + 2, "guardian-slot-b": FIRST + 3}
STARTS_IN, WAKES_IN = 8, 15  # seconds, a little quicker than the real thing
shop = load("bookshop")
awake_from = time.monotonic() + (WAKES_IN if "--asleep" in sys.argv else 0)
current: dict[str, tuple[subprocess.Popen, int]] = {}
deploys: dict[str, str] = {}
tasks: set[asyncio.Task] = set()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def start(name: str, version: str, deploy_id: str, wait_s: float) -> None:
    """Put a version together, start it, and send people there once it is healthy. The old one answers until then."""
    folder = Path(tempfile.mkdtemp(prefix=f"bookshop-{version}-"))
    for file, text in shop.files(version).items():
        (folder / file).write_text(text)
    port = free_port()
    command = [sys.executable, "-m", "uvicorn", "app:app", "--port", str(port), "--log-level", "critical"]
    proc = subprocess.Popen(command, cwd=folder, env={"PATH": os.environ["PATH"], "VERSION": version})
    await asyncio.sleep(wait_s)
    async with httpx.AsyncClient() as web:
        while deploys[deploy_id] != "canceled" and proc.poll() is None:
            with contextlib.suppress(httpx.HTTPError):
                if (await web.get(f"http://127.0.0.1:{port}/health")).status_code == 200:
                    old, current[name], deploys[deploy_id] = current.get(name), (proc, port), "live"
                    if old:
                        old[0].terminate()
                    return
            await asyncio.sleep(0.2)
    proc.terminate()
    if deploys[deploy_id] != "canceled":
        deploys[deploy_id] = "update_failed"


api = FastAPI()


@api.get("/services")
def services(name: str) -> list[dict]:
    url = f"http://127.0.0.1:{PORTS[name]}"
    return [{"service": {"id": name, "name": name, "serviceDetails": {"url": url}}}]


@api.post("/services/{name}/deploys")
async def deploy(name: str, body: dict) -> dict:
    deploy_id, version = secrets.token_hex(4), body["imageUrl"].rsplit("-", 1)[1]
    deploys[deploy_id] = "update_in_progress"
    task = asyncio.create_task(start(name, version, deploy_id, STARTS_IN))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return {"id": deploy_id, "status": "created"}


@api.get("/services/{name}/deploys/{deploy_id}")
def look(name: str, deploy_id: str) -> dict:
    return {"id": deploy_id, "status": deploys[deploy_id]}


@api.post("/services/{name}/deploys/{deploy_id}/cancel")
def cancel(name: str, deploy_id: str) -> dict:
    deploys[deploy_id] = "canceled"
    return {"id": deploy_id, "status": "canceled"}


def front(name: str) -> FastAPI:
    """The public address of one place: passes each request to whichever version is live there."""
    app, web = FastAPI(), asker()

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def forward(path: str, request: Request) -> Response:
        if time.monotonic() < awake_from:
            return Response(status_code=502)
        try:
            res = await web.request(request.method, f"http://127.0.0.1:{current[name][1]}/{path}")
        except httpx.HTTPError:
            return Response(status_code=502)
        keep = {k: res.headers[k] for k in ("x-version", "content-type", "cache-control") if k in res.headers}
        return Response(res.content, res.status_code, keep)

    return app


async def main() -> None:
    keys = load_keys()
    key = os.getenv("GUARDIAN_KEY") or keys.get("GUARDIAN_KEY")
    if not key:
        sys.exit("There is no key yet. Make one with: python3 trials/keys.py")
    os.environ.update(
        GUARDIAN_KEY=key,
        CLOUDFLARE_ACCOUNT_ID=keys.get("CLOUDFLARE_ACCOUNT_ID", ""),
        CLOUDFLARE_API_TOKEN=keys.get("CLOUDFLARE_API_TOKEN", ""),
        RENDER_API=f"http://127.0.0.1:{RENDER}",
        RENDER_API_KEY="none",
        GUARDIAN_PAGE=os.getenv("GUARDIAN_PAGE", "http://localhost:5173/release"),
    )
    apps = [(from_env(), FIRST), (api, RENDER), *((front(n), port) for n, port in PORTS.items())]
    servers = [uvicorn.Server(uvicorn.Config(a, port=port, log_level="warning")) for a, port in apps]
    try:
        for name in PORTS:
            deploys[name] = "update_in_progress"
            await start(name, shop.serving, name, 0)
        print(f"Guardian on http://127.0.0.1:{FIRST}. The page: cd frontend && npm run dev, then open /release")
        await asyncio.gather(*(s.serve() for s in servers))
    finally:
        for proc, _ in current.values():
            proc.terminate()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
