"""Seguimiento del repartidor en customer_orders

Slice 2 de comida-justa: docs/features/commerce/028-2026-09-18-pedido-enviado.md

EL REPARTIDOR NO ES USUARIO DE HAZLO SANO
───────────────────────────────────────────────────────────────────────────────
En esta etapa el repartidor es ocasional -un mototaxi, un familiar, el propio
vendedor en su moto-, no una flotilla fija. Pedirle cuenta para mandar una
coordenada mata la funcion antes de empezar. En vez de eso, el pedido lleva su
propio token: el vendedor comparte un enlace y quien lo abra puede mandar la
posicion de ESE pedido y de ninguno mas.

EL TOKEN NO SE INVALIDA APARTE
───────────────────────────────────────────────────────────────────────────────
No hay columna ni proceso que lo revoque. La escritura de la posicion exige
que el pedido siga en SHIPPED (lo decide comida-justa en el WHERE de su
UPDATE), asi que el enlace deja de servir solo en cuanto el pedido se entrega
o se cancela.

DOUBLE PRECISION Y NO POSTGIS
───────────────────────────────────────────────────────────────────────────────
`branches.location` es `geography(POINT,4326)` porque se consulta por
distancia en SQL (`ST_Distance`). Aqui no hay ninguna consulta por distancia:
es un punto que se escribe y se pinta en un mapa. El precedente que aplica es
`users.last_latitude`/`last_longitude`/`location_updated_at` -exactamente el
mismo caso, ultima posicion conocida de alguien- y por eso son columnas
sueltas, no geography.

TODO NULABLE
───────────────────────────────────────────────────────────────────────────────
Un pedido que nunca se despacha con repartidor no usa ninguna de las cuatro.

Revision ID: 0058_2026_09_25
Revises: 0057_2026_09_18
Create Date: 2026-09-25

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0058_2026_09_25"
down_revision: str | Sequence[str] | None = "0057_2026_09_18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "customer_orders"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("tracking_token", sa.Text(), nullable=True))
    op.add_column(_TABLE, sa.Column("courier_lat", sa.Double(), nullable=True))
    op.add_column(_TABLE, sa.Column("courier_lng", sa.Double(), nullable=True))
    op.add_column(
        _TABLE,
        sa.Column("courier_location_updated_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column(_TABLE, "courier_location_updated_at")
    op.drop_column(_TABLE, "courier_lng")
    op.drop_column(_TABLE, "courier_lat")
    op.drop_column(_TABLE, "tracking_token")
