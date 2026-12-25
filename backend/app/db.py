from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import Request
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

MIGRATIONS = Path(__file__).parent / "migrations"


def migrate(engine: Engine) -> None:
    """Bring the tables up to date, keeping what is saved in them."""
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if "scenario_runs" in tables and "alembic_version" not in tables:
            command.stamp(cfg, "0001")  # made before migrations existed, and already has the first tables
        command.upgrade(cfg, "head")


class Database:
    def __init__(self, url: str):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        elif url.startswith("sqlite:///"):
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(url, **kwargs)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)
        migrate(self.engine)

    def session(self) -> Session:
        return self.sessions()


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.db.session() as session:
        yield session
