"""Ventana local y repeticiones distintas para retos atomicos.

Revision ID: 0034_2026_08_11
Revises: 0033_2026_08_10
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0034_2026_08_11"
down_revision: str | None = "0033_2026_08_10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PROGRESS = "habit_challenge_progress"
_CELEBRATIONS = "habit_celebrations"
_REPETITIONS = "habit_repetitions"


def upgrade() -> None:
    op.add_column(_PROGRESS, sa.Column("timezone", sa.Text(), nullable=True))
    op.add_column(_PROGRESS, sa.Column("period_start_date", sa.Date(), nullable=True))
    op.add_column(_PROGRESS, sa.Column("period_end_date", sa.Date(), nullable=True))
    op.add_column(
        _PROGRESS,
        sa.Column("final_completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )

    op.drop_constraint(
        "habit_celebrations_known_milestone",
        _CELEBRATIONS,
        type_="check",
    )
    op.create_check_constraint(
        "habit_celebrations_known_milestone",
        _CELEBRATIONS,
        "milestone IN ('first_cycle', 'challenge_completed')",
    )

    op.create_table(
        _REPETITIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("challenge_key", sa.Text(), nullable=False),
        sa.Column("cycle_date", sa.Date(), nullable=False),
        sa.Column(
            "completed_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "challenge_key"],
            [f"{_PROGRESS}.user_id", f"{_PROGRESS}.challenge_key"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "user_id",
            "challenge_key",
            "cycle_date",
            name="uq_habit_repetitions_local_cycle",
        ),
    )
    op.create_index(
        "ix_habit_repetitions_challenge_date",
        _REPETITIONS,
        ["challenge_key", "cycle_date"],
    )


def downgrade() -> None:
    op.drop_table(_REPETITIONS)
    op.drop_constraint(
        "habit_celebrations_known_milestone",
        _CELEBRATIONS,
        type_="check",
    )
    op.create_check_constraint(
        "habit_celebrations_known_milestone",
        _CELEBRATIONS,
        "milestone IN ('first_cycle')",
    )
    op.drop_column(_PROGRESS, "final_completed_at")
    op.drop_column(_PROGRESS, "period_end_date")
    op.drop_column(_PROGRESS, "period_start_date")
    op.drop_column(_PROGRESS, "timezone")
