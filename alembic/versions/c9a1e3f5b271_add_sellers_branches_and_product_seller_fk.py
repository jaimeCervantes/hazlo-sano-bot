"""Add sellers, branches tables and product seller_id FK

Revision ID: c9a1e3f5b271
Revises: 01728328e3ea
Create Date: 2026-03-15 14:52:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import geoalchemy2


# revision identifiers, used by Alembic.
revision: str = 'c9a1e3f5b271'
down_revision: Union[str, Sequence[str], None] = '4362129c8e94'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # --- sellers table ---
    op.create_table(
        'sellers',
        sa.Column('id', sa.String(), primary_key=True, index=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('category', sa.String(), nullable=False),
        sa.Column('phone', sa.String(), nullable=False, unique=True, index=True),
        sa.Column('url', sa.String(), nullable=True),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # --- branches table (PostGIS required) ---
    op.execute('CREATE EXTENSION IF NOT EXISTS postgis;')
    op.create_table(
        'branches',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('seller_id', sa.String(), sa.ForeignKey('sellers.id'), nullable=False, index=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column(
            'location',
            geoalchemy2.Geography(geometry_type='POINT', srid=4326),
            nullable=False,
        ),
    )

    # --- add seller_id FK to products ---
    op.add_column('products', sa.Column('seller_id', sa.String(), nullable=True))
    op.create_index(op.f('ix_products_seller_id'), 'products', ['seller_id'], unique=False)
    op.create_foreign_key(
        'fk_products_seller_id',
        'products',
        'sellers',
        ['seller_id'],
        ['id'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_products_seller_id', 'products', type_='foreignkey')
    op.drop_index(op.f('ix_products_seller_id'), table_name='products')
    op.drop_column('products', 'seller_id')
    op.drop_table('branches')
    op.drop_table('sellers')
