"""Add address and map_url to branches

Revision ID: e7a3c1d84f62
Revises: 591a4257f245
Create Date: 2026-04-13 00:56:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e7a3c1d84f62"
down_revision: str | Sequence[str] | None = "591a4257f245"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("branches", sa.Column("address", sa.String(), nullable=True))
    op.add_column("branches", sa.Column("map_url", sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("branches", "map_url")
    op.drop_column("branches", "address")
