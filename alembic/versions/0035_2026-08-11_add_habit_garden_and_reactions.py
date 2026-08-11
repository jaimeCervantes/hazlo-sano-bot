"""Consentimiento agregado del jardin y reacciones idempotentes.

Revision ID: 0035_2026_08_11
Revises: 0034_2026_08_11
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0035_2026_08_11"
down_revision: str | None = "0034_2026_08_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PROGRESS = "habit_challenge_progress"
_REACTIONS = "habit_celebration_reactions"


def upgrade() -> None:
    op.add_column(
        _PROGRESS,
        sa.Column(
            "garden_sharing_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_table(
        _REACTIONS,
        sa.Column(
            "celebration_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("habit_celebrations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reacted_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("celebration_id", "user_id"),
    )


def downgrade() -> None:
    op.drop_table(_REACTIONS)
    op.drop_column(_PROGRESS, "garden_sharing_enabled")
