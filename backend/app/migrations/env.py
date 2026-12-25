"""Alembic's entry point. The app passes its own connection; the `alembic` command opens one."""

from alembic import context
from sqlalchemy import create_engine

from app.config import Settings
from app.orm import Base


def run(connection) -> None:
    # SQLite cannot alter most things in place, so Alembic rebuilds the table when it has to.
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if (shared := context.config.attributes.get("connection")) is not None:
    run(shared)
else:
    with create_engine(Settings.from_env().database_url).begin() as own:
        run(own)
