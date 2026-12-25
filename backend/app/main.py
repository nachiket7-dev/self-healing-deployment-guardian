from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from .api.routes import router
from .config import Settings
from .db import Database
from .domain.router import SafetyViolation
from .orm import RunRow
from .schemas import HealthOut
from .services import NotFound
from .sim.scenarios import SCENARIOS


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="Self-Healing Deployment Guardian",
        version="0.1.0",
        description="Watches a sandbox release, rolls back when it goes bad, and verifies recovery.",
    )
    app.state.settings = settings
    app.state.db = Database(settings.database_url)
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"]
    )

    @app.exception_handler(NotFound)
    async def _not_found(_: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(SafetyViolation)
    async def _unsafe(_: Request, exc: SafetyViolation) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.get("/api/health", response_model=HealthOut, tags=["meta"])
    def health() -> HealthOut:
        with app.state.db.session() as db:
            count = db.scalar(select(func.count()).select_from(RunRow)) or 0
        return HealthOut(status="ok", runs=count, scenarios=list(SCENARIOS))

    app.include_router(router, prefix="/api")
    return app


app = create_app()
