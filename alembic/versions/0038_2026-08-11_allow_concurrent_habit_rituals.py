"""Permite varios rituales de habitos concurrentes.

Revision ID: 0038_2026_08_11
Revises: 0037_2026_08_11
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0038_2026_08_11"
down_revision: str | None = "0037_2026_08_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "uq_habit_one_active_onboarding"
_PROGRESS = "habit_challenge_progress"


def upgrade() -> None:
    op.drop_index(_INDEX, table_name=_PROGRESS)


def downgrade() -> None:
    duplicate = (
        op.get_bind()
        .execute(
            sa.text(
                """
            SELECT 1
            FROM habit_challenge_progress
            WHERE active_for_onboarding = true
            GROUP BY user_id
            HAVING count(*) > 1
            LIMIT 1
            """
            )
        )
        .scalar()
    )
    if duplicate is not None:
        raise RuntimeError("Cannot restore one-active-ritual uniqueness while accounts have multiple active rituals.")

    op.create_index(
        _INDEX,
        _PROGRESS,
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("active_for_onboarding = true"),
    )
