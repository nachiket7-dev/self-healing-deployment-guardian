"""The guardian that is on the internet: one app, two places on Render, and the release room's calls.

Anyone may look. Starting a release and asking a question need the key until visitors get limits of their own (stage 3
of docs/VISION_PLAN.md). The simulator, its reset and its live runs are not part of this server.

    uvicorn app.online.server:from_env --factory"""

from __future__ import annotations

import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from ..api.security import refuse_other_sites
from ..domain.policy import PolicyConfig, ReleaseConfig
from .catalog import App, load
from .flow import Releases
from .helper import Helper, Model
from .slots import HostError, Slots

APP = "bookshop"
PASSED_ON = ("content-type", "cache-control", "x-version")  # of the shop's answer, to its visitor


@dataclass(frozen=True)
class OnlineSettings:
    key: str
    render_key: str
    page: str = "https://nachiket7-dev.github.io/self-healing-deployment-guardian/"
    cors_origins: tuple[str, ...] = ()  # the web pages that may ask for something
    render_api: str = "https://api.render.com/v1"
    ai_account: str = ""
    ai_token: str = ""

    @classmethod
    def from_env(cls) -> OnlineSettings:
        page = os.getenv("GUARDIAN_PAGE", cls.page)
        own = os.getenv("RENDER_EXTERNAL_URL", "")  # Render sets it; the shop's own buttons ask from there
        return cls(
            key=os.environ["GUARDIAN_KEY"],
            render_key=os.environ["RENDER_API_KEY"],
            page=page,
            cors_origins=tuple(o for o in ("/".join(page.split("/")[:3]), own) if o),
            render_api=os.getenv("RENDER_API", cls.render_api),
            ai_account=os.getenv("CLOUDFLARE_ACCOUNT_ID", ""),
            ai_token=os.getenv("CLOUDFLARE_API_TOKEN", ""),
        )


class StartIn(BaseModel):
    version: str = Field(max_length=20)


class QuestionIn(BaseModel):
    text: str = Field(min_length=1, max_length=ReleaseConfig.question_length)


def slots_for(app: App, settings: OnlineSettings) -> Slots:
    allowed = {v: f"{app.key}-{v}" for v in (app.serving, *app.releases)}
    return Slots(settings.render_key, allowed, settings.render_api)


def asker() -> httpx.AsyncClient:
    """Sends the test requests. It drops connections that were idle for 2 seconds: many servers do so after 5, which is
    also the time between two checks. A request sent just as the server hangs up fails, and a healthy app gets blamed."""
    return httpx.AsyncClient(timeout=30, limits=httpx.Limits(keepalive_expiry=2))


def create_app(
    settings: OnlineSettings,
    *,
    slots: Slots | None = None,
    web: httpx.AsyncClient | None = None,
    model: Model | None = None,
    cfg: PolicyConfig | None = None,
    steps: ReleaseConfig | None = None,
) -> FastAPI:
    app = load(APP)
    steps = steps or ReleaseConfig()
    if model is None and settings.ai_account and settings.ai_token:
        model = Model(settings.ai_account, settings.ai_token)
    helper = Helper(model, steps)
    web = web or asker()
    releases = Releases(app, slots or slots_for(app, settings), web, cfg, steps, helper.explain)
    boot, started = secrets.token_hex(4), time.monotonic()  # a new boot means everything here was forgotten

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await releases.close()

    api = FastAPI(
        title="Guardian online",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        dependencies=[Depends(refuse_other_sites)],
    )
    api.state.settings, api.state.releases = settings, releases
    api.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Guardian-Key"],
        max_age=600,
    )

    def locked(x_guardian_key: str = Header("")) -> None:
        if not hmac.compare_digest(x_guardian_key.encode(), settings.key.encode()):
            raise HTTPException(401, "That is not the key of this guardian.")

    @api.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse(settings.page)

    @api.get("/health")
    def health() -> dict:
        return {"version": "guardian", "up_s": round(time.monotonic() - started, 1)}

    @api.get("/api/room")
    def room() -> dict:
        """Everything the release room shows: the app, its releases with their plans, and the last release."""
        return {
            "boot": boot,
            "app": {"name": app.name, "about": app.about, "serving": app.serving},
            "releases": [
                {
                    "version": version,
                    "title": about["title"],
                    "changes": [{"file": c.file, "text": c.text} for c in app.changes(version)],
                    "plan": releases.plan(version),
                }
                for version, about in app.releases.items()
            ],
            "release": releases.last.shown() if releases.last else None,
            "watch_windows": steps.watch_windows,
        }

    @api.post("/api/releases", status_code=201, dependencies=[Depends(locked)])
    async def start(body: StartIn) -> dict:
        if releases.busy:
            raise HTTPException(409, f"Release {releases.last.version} is still going. Wait for it to end.")
        if body.version not in app.releases:
            raise HTTPException(404, f"{app.name} has no release {body.version}.")
        return releases.start(body.version).shown()

    @api.post("/api/releases/{number}/questions", status_code=202, dependencies=[Depends(locked)])
    async def question(number: int, body: QuestionIn) -> dict:
        r = releases.last
        if r is None or r.id != number:
            raise HTTPException(404, "That release is no longer in the guardian's memory.")
        if sum(e.kind == "question" for e in r.thread) >= steps.questions:
            raise HTTPException(429, f"That was question {steps.questions}, the most for one release.")
        if any(e.who == "helper" and e.pending for e in r.thread):
            raise HTTPException(409, "The helper is still busy with the last answer.")
        releases.spawn(helper.answer(r, " ".join(body.text.split())))
        return {"asked": True}

    @api.api_route("/shop/{path:path}", methods=["GET", "POST"])
    async def shop(path: str, request: Request) -> Response:
        """The app as a visitor sees it, from whichever version is serving. Nothing private is passed on to it."""
        try:
            res = await releases.visit(request.method, f"/{path}")
        except (httpx.HTTPError, TimeoutError, HostError):
            raise HTTPException(503, "The shop is waking up. Try again in half a minute.") from None
        return Response(
            res.content, res.status_code, {k: res.headers[k] for k in PASSED_ON if k in res.headers}
        )

    return api


def from_env() -> FastAPI:
    return create_app(OnlineSettings.from_env())
