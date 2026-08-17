"""La agenda: horario del proveedor y citas que no se pisan

Slice 4 de docs/features/cuatro-pilares-vivos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
El slice 3 dejó publicar un servicio y pedirlo, pero pedirlo es solo eso: una
solicitud que el proveedor contesta a mano, igual que ya hacía por WhatsApp. La
pregunta que se repite veinte veces es "¿tienes hueco el jueves?", y contestarla
es el trabajo que esta agenda le quita de encima.

EL HORARIO ES DEL PROVEEDOR, NO DEL SERVICIO
───────────────────────────────────────────────────────────────────────────────
Una masajista que ofrece "masaje 30 min" y "masaje 60 min" tiene UNA sola agenda:
no puede dar los dos a las 9:00. Si la disponibilidad colgara de cada publicación
—que es lo primero que se piensa— dos servicios del mismo proveedor se pisarían y
nadie se enteraría hasta que se presentaran dos personas.

Así que el horario cuelga de `sellers` y la duración de `posts`: el proveedor dice
CUÁNDO atiende, y cada servicio dice CUÁNTO ocupa.

LOS HUECOS NO SE GUARDAN
───────────────────────────────────────────────────────────────────────────────
No hay tabla de huecos libres. Materializarlos sería escribir un calendario
infinito y mantenerlo sincronizado con cada cita, cada cambio de horario y cada
día que el proveedor cierre.

Se derivan al vuelo sobre la ventana que se está mirando:

    huecos = horario semanal − excepciones − citas ya tomadas

Eso es una función pura en el dominio del sitio, que se prueba entera sin base de
datos. Aquí solo viven los tres datos que esa función necesita.

LO QUE IMPIDE QUE DOS PERSONAS TOMEN EL MISMO HUECO
───────────────────────────────────────────────────────────────────────────────
Comprobar-y-luego-insertar pierde la carrera: dos peticiones simultáneas leen
"libre" y las dos escriben. Da igual lo cuidadoso que sea el código de arriba.

Lo correcto es que lo impida la base, con una restricción de exclusión:

    EXCLUDE USING gist (seller_id WITH =, during WITH &&)
        WHERE (status <> 'CANCELLED')

`during` es un `tstzrange`, así que `&&` compara SOLAPAMIENTOS y no igualdades.
Un `UNIQUE(seller_id, starts_at)` —que es la solución que primero se ocurre—
dejaría pasar una cita de 9:30 encima de una de 9:00 que dura una hora: los
inicios son distintos, y el choque es real.

El `WHERE` es lo que hace que cancelar libere el hueco: una cita cancelada deja
de contar para la exclusión, sin borrarla ni perder su histórico.

Necesita `btree_gist`, porque `seller_id` es un `uuid` y GiST no sabe indexarlo
por sí solo; la extensión es la que añade esa clase de operadores.

`during` VA EN `customer_orders`, NO EN UNA TABLA NUEVA
───────────────────────────────────────────────────────────────────────────────
Una cita ES un pedido: se pide, el proveedor la confirma, se atiende o se
cancela. Esa es exactamente la máquina de estados que `customer_orders` ya tiene
(`PENDING → CONFIRMED → DELIVERED / CANCELLED`), con su aviso al vendedor y su
histórico de transiciones de la 0039 — que de paso contesta gratis "¿cuándo me la
confirmaron?".

Lo único que le faltaba a un pedido para ser una cita es CUÁNDO. Nullable, porque
un pedido de tres panes no ocurre a ninguna hora.

Revision ID: 0045_2026_08_16
Revises: 0044_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0045_2026_08_16"
down_revision: str | None = "0044_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_AVAILABILITY = "provider_availability"
_TIME_OFF = "provider_time_off"
_ORDERS = "customer_orders"

_NO_OVERLAP = "customer_orders_no_overlapping_appointments"
_WEEKDAY_RANGE = "provider_availability_weekday_is_a_weekday"
_HOURS_ORDER = "provider_availability_ends_after_it_starts"
_TIME_OFF_ORDER = "provider_time_off_ends_after_it_starts"


def upgrade() -> None:
    # `seller_id` es uuid y GiST no sabe indexarlo solo: esta extensión aporta
    # los operadores que faltan para poder mezclarlo con un rango.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # ── Cuándo atiende, semana tipo ───────────────────────────────────────────
    op.create_table(
        _AVAILABILITY,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "seller_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # 0 = domingo … 6 = sábado, igual que `EXTRACT(DOW)` de Postgres y que
        # `Date.getDay()` en el sitio. Elegir la misma convención que las dos
        # herramientas que lo van a leer evita una conversión y su bug.
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        # Hora local del proveedor, sin fecha: "los martes de 9 a 14" no es un
        # instante, es una regla que se repite.
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name=_WEEKDAY_RANGE),
        sa.CheckConstraint("ends_at > starts_at", name=_HOURS_ORDER),
    )
    op.create_index("ix_provider_availability_seller", _AVAILABILITY, ["seller_id"])

    # ── Cuándo NO atiende, aunque tocara ─────────────────────────────────────
    # Vacaciones, un puente, la tarde que cerró. Se guarda como rango de
    # instantes y no como fecha suelta para que quepa "el jueves solo por la
    # mañana" sin inventar otra tabla.
    op.create_table(
        _TIME_OFF,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "seller_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("ends_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint("ends_at > starts_at", name=_TIME_OFF_ORDER),
    )
    op.create_index("ix_provider_time_off_seller", _TIME_OFF, ["seller_id"])

    # ── La cita: un pedido con un cuándo ─────────────────────────────────────
    op.add_column(
        _ORDERS,
        sa.Column("during", postgresql.TSTZRANGE(), nullable=True),
    )

    # Lo que impide de verdad que dos personas se queden con el mismo hueco.
    # `&&` es solapamiento, no igualdad: un UNIQUE sobre la hora de inicio
    # dejaría pasar una cita de 9:30 encima de una de 9:00 que dura una hora.
    op.execute(
        f"""
        ALTER TABLE {_ORDERS}
        ADD CONSTRAINT {_NO_OVERLAP}
        EXCLUDE USING gist (seller_id WITH =, during WITH &&)
        WHERE (during IS NOT NULL AND status <> 'CANCELLED')
        """
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE {_ORDERS} DROP CONSTRAINT {_NO_OVERLAP}")
    op.drop_column(_ORDERS, "during")
    op.drop_index("ix_provider_time_off_seller", table_name=_TIME_OFF)
    op.drop_table(_TIME_OFF)
    op.drop_index("ix_provider_availability_seller", table_name=_AVAILABILITY)
    op.drop_table(_AVAILABILITY)
    # `btree_gist` no se quita: puede haberla pedido otra cosa.
