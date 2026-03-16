"""add user location columns

Revision ID: 69113f019ca5
Revises: d4e2f6a8c310
Create Date: 2026-03-15 19:45:48.698050

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '69113f019ca5'
down_revision: Union[str, Sequence[str], None] = 'd4e2f6a8c310'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('last_latitude', sa.Float(), nullable=True))
    op.add_column('users', sa.Column('last_longitude', sa.Float(), nullable=True))
    op.add_column('users', sa.Column('location_updated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'location_updated_at')
    op.drop_column('users', 'last_longitude')
    op.drop_column('users', 'last_latitude')
