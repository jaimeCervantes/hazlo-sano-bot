"""Una sola practica activa durante onboarding.

Revision ID: 0036_2026_08_11
Revises: 0035_2026_08_11
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0036_2026_08_11"
down_revision: str | None = "0035_2026_08_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PROGRESS = "habit_challenge_progress"


def upgrade() -> None:
    op.add_column(
        _PROGRESS,
        sa.Column(
            "active_for_onboarding",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_index(
        "uq_habit_one_active_onboarding",
        _PROGRESS,
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("active_for_onboarding = true"),
    )


def downgrade() -> None:
    op.drop_index("uq_habit_one_active_onboarding", table_name=_PROGRESS)
    op.drop_column(_PROGRESS, "active_for_onboarding")
