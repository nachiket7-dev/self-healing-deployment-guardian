"""Runs that are still going: a status, the reason if one failed, and how much its clock is sped up."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenario_runs", sa.Column("status", sa.String(16), nullable=False, server_default="finished")
    )
    op.add_column("scenario_runs", sa.Column("time_scale", sa.Float(), nullable=False, server_default="1"))
    op.add_column("scenario_runs", sa.Column("error", sa.String(400), nullable=True))
    # Until now every live run used 5 s windows shrunk by its time scale, so its scale can be read back.
    op.execute(
        "UPDATE scenario_runs SET time_scale = json_extract(config, '$.window_seconds') / 5.0 WHERE mode = 'live'"
    )


def downgrade() -> None:
    for column in ("error", "time_scale", "status"):
        op.drop_column("scenario_runs", column)
