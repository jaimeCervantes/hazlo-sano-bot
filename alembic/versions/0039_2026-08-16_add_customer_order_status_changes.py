"""Histórico de los pasos de un pedido del sitio

Slice 8 de docs/features/pedidos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
`customer_orders` guarda el estado actual y `updated_at`, que dice desde cuándo está
en él. Eso basta para saber en qué va un pedido y NO basta para saber por dónde pasó:
cada transición pisa el `updated_at` de la anterior.

El único pedido que se ha movido de verdad lo demuestra. Se creó el 2026-08-10 a las
01:58 y su `updated_at` dice 03:25. Sabemos que tardó 1 h 27 min en total, y cuándo se
aceptó y cuándo empezó a prepararse se perdió al escribirse el paso siguiente encima.

Inventario del 2026-08-16: 7 pedidos, de los cuales SEIS siguen en PENDING sin que
nadie los haya tocado nunca, y 1 DELIVERED. El histórico no llega tarde — llega antes
de que haya casi nada que perder.

Y desbloquea algo concreto: el slice del pago en línea está condicionado, por escrito,
a responder «cuántos se caen entre PENDING y DELIVERED». Hoy esa pregunta no tiene
respuesta posible, y no por falta de volumen sino por falta de historial.

SÓLO TRANSICIONES: NO HAY FILA DE NACIMIENTO
───────────────────────────────────────────────────────────────────────────────
Se consideró que cada pedido estrenara una fila `(null → PENDING)` al crearse, para
que el recorrido se leyera entero de esta tabla. Se descartó: `customer_orders.
created_at` YA es «cuándo pasó a PENDING», y repetirlo aquí sería una copia
denormalizada — exactamente lo que la 0032 evitó al no crear una columna `total`.

La consecuencia es buena: `from_status` es NOT NULL y no hay que interpretar nulos al
leer. Una fila de esta tabla siempre significa lo mismo, un cambio de A a B.

NO SE RELLENA HACIA ATRÁS
───────────────────────────────────────────────────────────────────────────────
De los 7 pedidos, sólo el entregado se movió alguna vez, y de él sabemos CUÁNDO
terminó pero no por dónde pasó. Escribir un `PREPARING → DELIVERED` inventado sería
fabricar datos en una base compartida para que una pantalla se vea completa.

La tabla nace vacía y se llena desde el primer cambio posterior a esta migración. Los
pedidos de antes se siguen leyendo: `created_at` dice cuándo se hicieron y
`updated_at` cuándo entraron a su estado actual, que para un DELIVERED es exactamente
la fecha en que se entregó. Lo que no tendrán nunca es el tramo intermedio, y la web
lo dice en vez de disimularlo.

`changed_by` ES NULLABLE A PROPÓSITO
───────────────────────────────────────────────────────────────────────────────
Hoy quien mueve un pedido siempre es el vendedor, desde su panel. Se guarda igual
porque el día que haya dos personas atendiendo la misma tienda, «¿quién canceló
esto?» no se puede reconstruir hacia atrás. Nullable porque el pago en línea y el bot
moverán pedidos sin que haya una sesión detrás, y una FK obligatoria a `users`
obligaría entonces a inventarse un usuario de sistema.

`ON DELETE SET NULL` por el mismo motivo que `customer_order_items.post_id`: el
histórico no puede bloquear para siempre el borrado de una cuenta.

EL ENUM YA EXISTE Y NO SE TOCA
───────────────────────────────────────────────────────────────────────────────
`orderstatus` lo creó el bot y lo comparten las dos tablas de pedidos. Se REFERENCIA
con `create_type=False`, igual que en la 0032. Qué transición es válida lo sigue
decidiendo el dominio de la web (`src/domain/order/order.ts`) y no un CHECK aquí: son
reglas que van a cambiar —con el pago, PAID se mete en medio— y meterlas en la base
obligaría a una migración por cada cambio de negocio.

SIN ÍNDICE MÁS ALLÁ DEL DE `order_id`
───────────────────────────────────────────────────────────────────────────────
Un pedido tiene como mucho cuatro transiciones en toda su vida, así que la lectura
normal —el recorrido de UN pedido— se resuelve con el índice de la FK. El umbral para
añadir otro es que alguien empiece a preguntarle a la tabla por rangos de fecha para
sacar métricas; ese día se sabrá por qué columna, que hoy sería adivinar.

Revision ID: 0039_2026_08_16
Revises: 0038_2026_08_11
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0039_2026_08_16"
down_revision: str | None = "0038_2026_08_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHANGES = "customer_order_status_changes"
_ORDERS = "customer_orders"

# `create_type=False`: el tipo ya existe desde que el bot creó `orders`.
_ORDER_STATUS = postgresql.ENUM(
    "DRAFT",
    "PENDING",
    "CONFIRMED",
    "PAID",
    "PREPARING",
    "DELIVERED",
    "CANCELLED",
    name="orderstatus",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        _CHANGES,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "order_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_ORDERS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # De dónde venía. NOT NULL: esta tabla guarda cambios, no nacimientos.
        sa.Column("from_status", _ORDER_STATUS, nullable=False),
        sa.Column("to_status", _ORDER_STATUS, nullable=False),
        sa.Column(
            "changed_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Quién lo movió. Nulo cuando no hay una persona detrás (el pago, el bot).
        sa.Column(
            "changed_by",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # Un paso que no cambia nada no es un paso: si esto llegara a pasar, es un bug.
        sa.CheckConstraint(
            "from_status <> to_status",
            name="customer_order_status_changes_actually_changes",
        ),
    )

    # La lectura normal: el recorrido de UN pedido, en orden.
    op.create_index(
        f"ix_{_CHANGES}_order",
        _CHANGES,
        ["order_id", "changed_at"],
    )


def downgrade() -> None:
    op.drop_index(f"ix_{_CHANGES}_order", table_name=_CHANGES)
    op.drop_table(_CHANGES)
