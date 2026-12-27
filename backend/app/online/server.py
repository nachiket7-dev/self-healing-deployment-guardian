"""The guardian that is on the internet: one app, two places on Render, and the release room's calls.

Anyone may look. Starting a release, keeping it and asking a question need the key until visitors get limits of their
own (stage 3 of docs/VISION_PLAN.md). The simulator, its reset and its live runs are not part of this server.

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
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from ..api.security import refuse_other_sites
from ..domain.policy import PolicyConfig, ReleaseConfig
from .catalog import App, load
from .flow import Refused, Releases
from .helper import Helper, Model
from .record import Record, clean
from .slots import HostError, Slots
from .store import Memory, Postgres, Store

APP = "bookshop"
PASSED_ON = ("content-type", "cache-control", "x-version")  # of the shop's answer, to its visitor
WAKING = "Still waking up. Try again in half a minute."


@dataclass(frozen=True)
class OnlineSettings:
    key: str
    render_key: str
    page: str = "https://nachiket7-dev.github.io/self-healing-deployment-guardian/"
    cors_origins: tuple[str, ...] = ()  # the web pages that may ask for something
    render_api: str = "https://api.render.com/v1"
    ai_account: str = ""
    ai_token: str = ""
    database: str = ""  # where past releases are kept; without it they are gone after a restart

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
            database=os.getenv("DATABASE_URL", ""),
        )


class StartIn(BaseModel):
    version: str = Field(max_length=20)


class DecisionIn(BaseModel):
    question: int  # the one that is being answered: an answer to an older one must not count
    keep: bool


class QuestionIn(BaseModel):
    text: str = Field(min_length=1, max_length=ReleaseConfig.question_length)


def slots_for(app: App, settings: OnlineSettings) -> Slots:
    allowed = {v: f"{app.key}-{v}" for v in app.releases}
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
    store: Store | None = None,
    cfg: PolicyConfig | None = None,
    steps: ReleaseConfig | None = None,
) -> FastAPI:
    app = load(APP)
    steps = steps or ReleaseConfig()
    if model is None and settings.ai_account and settings.ai_token:
        model = Model(settings.ai_account, settings.ai_token)
    helper = Helper(model, steps)
    web = web or asker()
    boot = secrets.token_hex(4)  # a new one tells an open page that the guardian was started again
    started = time.monotonic()
    store = store or (Postgres(settings.database, boot) if settings.database else Memory())
    releases = Releases(app, slots or slots_for(app, settings), web, cfg, steps, helper.explain, store)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        releases.spawn(releases.load())  # not waited for: Render wants an answer from a new start soon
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
    # An open page asks every 1.5 seconds, and a free server may send 5 GB a month. This makes it an eighth.
    api.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=4)

    async def awake() -> None:
        """Before the past was read it is not known which version was kept, and nobody may get a wrong one."""
        if not releases.ready:
            raise HTTPException(503, WAKING)

    def locked(x_guardian_key: str = Header("")) -> None:
        if not hmac.compare_digest(x_guardian_key.encode(), settings.key.encode()):
            raise HTTPException(401, "That is not the key of this guardian.")

    @api.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse(settings.page)

    @api.get("/health")
    def health() -> dict:
        return {"version": "guardian", "up_s": round(time.monotonic() - started, 1)}

    @api.exception_handler(Refused)
    async def refused(_: Request, why: Refused) -> JSONResponse:
        return JSONResponse({"detail": str(why)}, 409)

    def found(number: int) -> Record:
        for r in releases.all:
            if r.id == number:
                return r
        raise HTTPException(404, "That release is not in the guardian's memory.")

    @api.get("/api/room", dependencies=[Depends(awake)])
    def room() -> dict:
        """Everything the release room shows: the app, its releases with their plans, the last one and the past ones."""
        return {
            "boot": boot,
            "app": {"name": app.name, "about": app.about, "serving": releases.serving},
            "releases": [
                {
                    "version": version,
                    "title": about["title"],
                    "changes": [
                        {"file": c.file, "text": c.text} for c in app.changes(version, releases.serving)
                    ],
                    "plan": releases.plan(version),
                }
                for version, about in app.releases.items()
                if version != releases.serving
            ],
            "release": releases.last.shown() if releases.last else None,
            "watch_windows": steps.watch_windows,
            "history": {
                "lasting": store.lasting,
                "trouble": releases.trouble,
                "releases": [
                    {
                        "id": r.id,
                        "version": r.version,
                        "title": r.title,
                        "from_version": r.old,
                        "outcome": r.outcome,
                        "started_at": r.started.isoformat(timespec="seconds"),
                    }
                    for r in releases.all
                    if r.phase == "ended"
                ],
            },
        }

    @api.get("/api/releases/{number}", dependencies=[Depends(awake)])
    def one(number: int) -> dict:
        """A release from the past, as it was shown then."""
        return found(number).shown()

    @api.post("/api/releases", status_code=201, dependencies=[Depends(locked)])
    async def start(body: StartIn) -> dict:
        if body.version not in app.releases:
            raise HTTPException(404, f"{app.name} has no release {body.version}.")
        return releases.start(body.version).shown()

    @api.post("/api/releases/{number}/decision", dependencies=[Depends(locked)])
    async def decision(number: int, body: DecisionIn) -> dict:
        """Keep the new version, or go back to the old one."""
        return releases.decide(number, body.question, body.keep).shown()

    @api.post("/api/releases/{number}/questions", status_code=202, dependencies=[Depends(locked)])
    async def question(number: int, body: QuestionIn) -> dict:
        r = found(number)
        if r is not releases.last:
            raise HTTPException(409, "I answer questions about the last release only.")
        if sum(e.kind == "question" for e in r.thread) >= steps.questions:
            raise HTTPException(429, f"That was question {steps.questions}, the most for one release.")
        if any(e.who == "helper" and e.pending for e in r.thread):
            raise HTTPException(409, "The helper is still busy with the last answer.")
        if not (text := clean(body.text, steps.question_length)):
            raise HTTPException(422, "There is no question in that.")

        async def answer() -> None:
            await helper.answer(r, text)
            releases.save(r)

        releases.spawn(answer())
        return {"asked": True}

    @api.api_route("/shop/{path:path}", methods=["GET", "POST"], dependencies=[Depends(awake)])
    async def shop(path: str, request: Request) -> Response:
        """The app as a visitor sees it, from whichever version is serving. Nothing private is passed on to it."""
        try:
            res = await releases.places.visit(request.method, f"/{path}")
        except (httpx.HTTPError, TimeoutError, HostError):
            raise HTTPException(503, WAKING) from None
        if res.status_code == 502:  # Render itself says that while a place is asleep
            raise HTTPException(503, WAKING)
        return Response(
            res.content, res.status_code, {k: res.headers[k] for k in PASSED_ON if k in res.headers}
        )

    return api


def from_env() -> FastAPI:
    return create_app(OnlineSettings.from_env())
