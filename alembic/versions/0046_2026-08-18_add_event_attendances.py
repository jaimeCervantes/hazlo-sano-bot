"""Asistencias confirmadas a eventos

Slice 2 de docs/features/asistencia-eventos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
El slice 1 abre WhatsApp para avisar al creador, pero esa intención vive fuera de
la plataforma: no hay contador, no hay persistencia y el creador no podrá ver una
lista sin revisar chats.

Esta tabla guarda el RSVP mínimo: una persona confirmó que va a asistir a una
publicación de tipo evento.

UNA ASISTENCIA POR PERSONA Y EVENTO
───────────────────────────────────────────────────────────────────────────────
`UNIQUE(post_id, user_id)` sostiene el contador. Sin esa restricción, una misma
persona podría inflar el número desde dos pestañas, recargando la acción o
mandando una petición a mano.

Por eso confirmar asistencia exige sesión: sin identidad no hay una fila estable
que contar ni una forma honesta de impedir duplicados.

`ON DELETE CASCADE` EN LAS DOS FKs
───────────────────────────────────────────────────────────────────────────────
Si se borra el evento, sus asistencias dejan de tener significado. Si se borra la
cuenta, esa asistencia pierde la identidad que la hacía contar como una persona
real. Mantenerla con `user_id` nulo rompería el contrato del UNIQUE y haría que
el contador sobreviviera a cuentas que ya no existen.

Revision ID: 0046_2026_08_18
Revises: 0045_2026_08_16
Create Date: 2026-08-18

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0046_2026_08_18"
down_revision: str | None = "0045_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ATTENDANCES = "event_attendances"
_ONE_PER_PERSON = "event_attendances_one_per_person"
_BY_POST = "ix_event_attendances_post_id"


def upgrade() -> None:
    op.create_table(
        _ATTENDANCES,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Quién confirmó. NOT NULL: sin identidad no hay a qué aplicarle el UNIQUE.
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Lo que hace que "12 asistentes" signifique doce personas.
        sa.UniqueConstraint("post_id", "user_id", name=_ONE_PER_PERSON),
    )

    # La ficha del evento lee el contador por publicación.
    op.create_index(_BY_POST, _ATTENDANCES, ["post_id"])


def downgrade() -> None:
    op.drop_index(_BY_POST, table_name=_ATTENDANCES)
    op.drop_table(_ATTENDANCES)
