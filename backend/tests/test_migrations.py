"""Migrations: an old database keeps its runs, and the tables always match the models."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.db import MIGRATIONS, Database
from app.domain.policy import PolicyConfig
from app.orm import Base
from app.services import get_run


@pytest.fixture()
def old_database(tmp_path) -> str:
    """A database from before migrations: the first tables, two runs, and no version table."""
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path}")
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "0001")
    engine.dispose()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE alembic_version")
        for mode, scale in (("virtual", 1.0), ("live", 0.2)):
            config = json.dumps(asdict(PolicyConfig().scaled(scale)))
            db.execute(
                "INSERT INTO scenario_runs (scenario, seed, mode, created_at, outcome, summary, baseline, config) "
                "VALUES ('hard_fault', 7, ?, '2026-12-01 10:00:00', 'resolved', '{}', '{}', ?)",
                (mode, config),
            )
    db.close()
    return f"sqlite:///{path}"


def test_an_old_database_is_upgraded_and_keeps_its_runs(old_database):
    for _ in range(2):  # the second start finds nothing left to do
        with Database(old_database).session() as session:
            virtual, live = get_run(session, 1), get_run(session, 2)
    assert (virtual.seed, virtual.outcome, virtual.status, virtual.error) == (7, "resolved", "finished", None)
    assert virtual.time_scale == 1.0 and live.time_scale == pytest.approx(0.2)


def test_the_tests_never_open_the_real_database():
    from app.main import app

    assert str(app.state.db.engine.url) == "sqlite://"


def test_the_migrations_produce_exactly_the_tables_in_the_models(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'new.db'}")
    with db.engine.connect() as connection:
        assert set(inspect(connection).get_table_names()) == {*Base.metadata.tables, "alembic_version"}
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []
