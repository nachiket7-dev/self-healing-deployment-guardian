"""The guardian that is on the internet: one app, two places on Render, and the release room's calls.

Anyone may look, start a release, answer for the one they started (keep it, or not? do what was suggested?), and ask
questions, all within limits (visitors.py).
The owner's key lifts the limits. The simulator, its reset and its live runs are not part of this server.

    uvicorn app.online.server:from_env --factory"""

from __future__ import annotations

import hmac
import os
import secrets
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from ..api.security import refuse_other_sites
from ..domain.policy import PolicyConfig, ReleaseConfig
from .asleep import WAKING, closed
from .catalog import App, load
from .flow import Refused, Releases
from .helper import Helper, Model
from .packed import Packed, Shared
from .places import Closed
from .record import Person, Record, clean
from .slots import HostError, Slots
from .store import Memory, Postgres, Store
from .visitors import MINUTE, REAL_ADDRESS, Limit, SmallRequests, TooMany, Visitors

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
    ticket: str = Field("", max_length=64)  # from the one who started the release


class AnswerIn(BaseModel):
    suggestion: int  # the one that is being answered
    accept: bool
    ticket: str = Field("", max_length=64)


class QuestionIn(BaseModel):
    text: str = Field(min_length=1, max_length=ReleaseConfig.question_length)


def slots_for(app: App, settings: OnlineSettings) -> Slots:
    allowed = {v: f"{app.key}-{v}" for v in app.versions}
    return Slots(settings.render_key, allowed, settings.render_api)


def person(is_owner: bool) -> Person:
    return "owner" if is_owner else "visitor"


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
    visitors = Visitors()
    a_release = Limit("releases", steps.releases_each)
    a_question = Limit("questions", steps.questions_each, steps.questions_a_day)
    a_page = Limit("pages", steps.pages_a_minute, within_s=MINUTE)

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
    api.state.settings, api.state.releases, api.state.helper = settings, releases, helper
    api.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Guardian-Key"],
        max_age=600,
    )
    api.add_middleware(
        GZipMiddleware, minimum_size=1000, compresslevel=4
    )  # what `packed.py` has not packed yet
    api.add_middleware(SmallRequests, most=steps.request_bytes)

    async def awake() -> None:
        """Before the past was read it is not known which version was kept, and nobody may get a wrong one."""
        if not releases.ready:
            raise HTTPException(503, WAKING)

    def owner(x_guardian_key: str = Header("")) -> bool:
        """Whoever has the key has no limits. A wrong one is refused, so that nobody believes theirs was accepted."""
        if x_guardian_key and not hmac.compare_digest(x_guardian_key.encode(), settings.key.encode()):
            raise HTTPException(401, "That is not the key of this guardian.")
        return bool(x_guardian_key)

    @api.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse(settings.page)

    @api.get("/robots.txt")
    def robots() -> PlainTextResponse:
        """A search engine that follows the links of the shop would wake all three services, again and again."""
        return PlainTextResponse("User-agent: *\nDisallow: /\n")

    @api.get("/health")
    def health(request: Request) -> dict:
        up_s = round(time.monotonic() - started, 1)
        return {"version": "guardian", "up_s": up_s, "knows_visitors_apart": REAL_ADDRESS in request.headers}

    @api.exception_handler(Refused)
    async def refused(_: Request, why: Refused) -> JSONResponse:
        return JSONResponse({"detail": str(why)}, 409)

    @api.exception_handler(TooMany)
    async def too_many(_: Request, why: TooMany) -> JSONResponse:
        return JSONResponse({"detail": str(why)}, 429, {"Retry-After": str(why.wait_s)})

    def found(number: int) -> Record:
        for r in releases.all:
            if r.id == number:
                return r
        raise HTTPException(404, "That release is not in the guardian's memory.")

    def everything() -> dict:
        """What the release room shows: the app, its releases with their plans, the last one and the past ones."""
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
            "limits": {
                "releases": steps.releases_a_day,
                "left": releases.left,
                "next_at": releases.next_at.isoformat(timespec="seconds") if releases.next_at else None,
            },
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

    shared = Shared(everything, steps.room_s)

    @api.get("/api/room", dependencies=[Depends(awake)])
    async def room(request: Request) -> Response:
        return shared.get().answer(request)

    @api.get("/api/releases/{number}", dependencies=[Depends(awake)])
    async def one(number: int, request: Request) -> Response:
        """A release from the past, as it was shown then."""
        return Packed(found(number).shown()).answer(request)

    def begin(request: Request, is_owner: bool, release: Callable[[], Record]) -> dict:
        """Every release begins here, whatever led to it, so that none gets around the limits."""
        who = visitors.who(request)
        if not is_owner:
            visitors.check(a_release, who)
            if free := releases.next_at:
                rule = a_release.rule(steps.releases_a_day, "everybody together")
                raise TooMany(rule, (free - datetime.now(UTC)).total_seconds())
        r = release()
        if not is_owner:
            visitors.count(a_release, who)
        shared.forget()
        return r.shown() | {"ticket": r.ticket}

    def who_answers(r: Record, ticket: str, is_owner: bool) -> Person:
        """The owner, or the one who started the release. Whoever has the ticket did, maybe with the owner's key."""
        if is_owner:
            return "owner"
        if not hmac.compare_digest(ticket.encode(), r.ticket.encode()):
            raise HTTPException(403, "Only the one who started this release can answer that.")
        return r.decided[0].who

    @api.post("/api/releases", status_code=201)
    async def start(body: StartIn, request: Request, is_owner: bool = Depends(owner)) -> dict:
        if body.version not in app.releases:
            raise HTTPException(404, f"{app.name} has no release {body.version}.")
        return begin(request, is_owner, lambda: releases.start(body.version, person(is_owner)))

    @api.post("/api/releases/{number}/decision")
    async def decision(number: int, body: DecisionIn, is_owner: bool = Depends(owner)) -> dict:
        """Keep the new version, or go back to the old one. That is for the one who started the release."""
        r = found(number)
        by = who_answers(r, body.ticket, is_owner) if r.question else person(is_owner)
        releases.decide(number, body.question, body.keep, by)
        shared.forget()
        return r.shown()

    @api.post("/api/releases/{number}/suggestion")
    async def suggestion(
        number: int, body: AnswerIn, request: Request, is_owner: bool = Depends(owner)
    ) -> dict:
        """A yes or no to what was suggested after a release. A yes begins the next one and answers with that."""
        found(number)
        r, _ = releases.suggested(number, body.suggestion)
        by = who_answers(r, body.ticket, is_owner)

        def answer() -> Record:
            return releases.answer(number, body.suggestion, body.accept, by)

        if body.accept:
            return begin(request, is_owner, answer)
        answer()
        shared.forget()
        return r.shown()

    @api.post("/api/releases/{number}/questions")
    async def question(
        number: int, body: QuestionIn, request: Request, is_owner: bool = Depends(owner)
    ) -> dict:
        """Answers the one who asks, and nobody else. The question is not kept."""
        r = found(number)
        if not (text := clean(body.text, steps.question_length)):
            raise HTTPException(422, "There is no question in that.")
        if not is_owner:
            visitors.check(a_question, who := visitors.who(request))
            visitors.count(a_question, who)
        return asdict(await helper.answer(r, text))

    @api.api_route("/shop/{path:path}", methods=["GET", "POST"])
    async def shop(path: str, request: Request) -> Response:
        """The app as a visitor sees it, from whichever version is serving. Nothing private is passed on to it."""
        if not releases.ready:
            return closed(request)
        visitors.check(a_page, who := visitors.who(request))
        visitors.count(a_page, who)
        try:
            res = await releases.places.visit(request.method, f"/{path}")
        except Closed as err:
            return closed(request, str(err))
        except (httpx.HTTPError, TimeoutError, HostError):
            return closed(request)
        if res.status_code == 502:  # Render itself says that while a place is asleep
            return closed(request)
        return Response(
            res.content, res.status_code, {k: res.headers[k] for k in PASSED_ON if k in res.headers}
        )

    return api


def from_env() -> FastAPI:
    return create_app(OnlineSettings.from_env())
