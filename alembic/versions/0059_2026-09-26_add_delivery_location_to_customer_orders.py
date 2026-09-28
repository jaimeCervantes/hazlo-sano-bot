"""Ubicacion de entrega en customer_orders

Slice 3 de comida-justa: docs/features/commerce/028-2026-09-18-pedido-enviado.md

EL DESTINO VIVE EN EL PEDIDO, NO EN LA CUENTA
───────────────────────────────────────────────────────────────────────────────
El sitio no guarda ninguna direccion de entrega: la logistica se coordina por
WhatsApp. `users.last_latitude` existe, pero es "la ultima vez que alguien
compartio su ubicacion por cualquier motivo" -pudo ser hace dias, desde otro
lugar-. Usarla como destino de una entrega concreta seria una suposicion
floja. Por eso cada pedido lleva su propio destino: el comprador lo comparte
al confirmar (mejor esfuerzo, mismo clic) o despues desde la ficha.

DOUBLE PRECISION Y NO POSTGIS
───────────────────────────────────────────────────────────────────────────────
Mismo criterio que `courier_lat`/`courier_lng` (0058): columnas sueltas. La
distancia al repartidor la calcula comida-justa con `ST_Distance` sobre
puntos armados al vuelo (`ST_MakePoint(lng, lat)::geography`); para eso no
hace falta que la columna sea geography, y no hay consultas por distancia que
pidan un indice espacial.

TODO NULABLE
───────────────────────────────────────────────────────────────────────────────
Compartir el destino es opcional: si el navegador no contesta a tiempo o el
comprador lo niega, el pedido se registra igual, sin destino.

Revision ID: 0059_2026_09_26
Revises: 0058_2026_09_25
Create Date: 2026-09-26

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0059_2026_09_26"
down_revision: str | Sequence[str] | None = "0058_2026_09_25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "customer_orders"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("delivery_lat", sa.Double(), nullable=True))
    op.add_column(_TABLE, sa.Column("delivery_lng", sa.Double(), nullable=True))
    op.add_column(
        _TABLE,
        sa.Column("delivery_location_updated_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column(_TABLE, "delivery_location_updated_at")
    op.drop_column(_TABLE, "delivery_lng")
    op.drop_column(_TABLE, "delivery_lat")
