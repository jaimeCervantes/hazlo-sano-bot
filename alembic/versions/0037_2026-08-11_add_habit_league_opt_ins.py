"""Opt-in revocable para liga semanal condicionada.

Revision ID: 0037_2026_08_11
Revises: 0036_2026_08_11
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0037_2026_08_11"
down_revision: str | None = "0036_2026_08_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OPT_INS = "habit_league_opt_ins"


def upgrade() -> None:
    op.create_table(
        _OPT_INS,
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "opted_in_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("withdrawn_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table(_OPT_INS)
