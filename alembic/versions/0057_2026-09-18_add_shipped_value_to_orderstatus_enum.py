"""Add SHIPPED value to orderstatus enum

comida-justa slice: el vendedor podra marcar un pedido como "enviado" entre
PREPARING y DELIVERED, paso previo al tracking GPS del repartidor. Esta tabla
compartida (orders/customer_orders) la administra este repo via Alembic; el
sitio web solo la refleja.

Revision ID: 0057_2026_09_18
Revises: 0056_2026_09_16
Create Date: 2026-09-18

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057_2026_09_18"
down_revision: str | Sequence[str] | None = "0056_2026_09_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE orderstatus ADD VALUE IF NOT EXISTS 'SHIPPED'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
