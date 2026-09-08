"""Reacciones de apoyo para publicaciones de practica

Slice 3 de comida-justa: docs/features/community/010-2026-09-06-practicas-como-publicaciones.md

EL RECONOCIMIENTO VIVE EN LA PUBLICACION
───────────────────────────────────────────────────────────────────────────────
Una practica con evidencia ya es una publicacion social. Si alguien la apoya,
el gesto debe quedar pegado al post para que el feed, el detalle y los futuros
comentarios cuenten la misma cosa.

UNA PERSONA, UN APOYO
───────────────────────────────────────────────────────────────────────────────
`UNIQUE(post_id, user_id)` sostiene el contador. Sin esa restriccion, recargar
una accion, repetir desde dos pestanas o mandar una peticion manual inflaria la
senal social. La reaccion exige sesion por la misma razon: sin identidad no hay
una fila estable que contar ni una forma honesta de retirar el apoyo.

NO ES GAMIFICACION DE PROGRESO
───────────────────────────────────────────────────────────────────────────────
Esta tabla no apunta a `habit_repetitions` ni a `user_practices`. Apoyar reconoce
la publicacion, pero no cambia el avance semanal ni crea puntos. Ese contrato lo
mantiene el sitio leyendo y escribiendo solo aqui para reacciones.

Revision ID: 0055_2026_09_07
Revises: 0054_2026_09_05
Create Date: 2026-09-07

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0055_2026_09_07"
down_revision: str | None = "0054_2026_09_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REACTIONS = "post_reactions"
_ONE_PER_PERSON = "post_reactions_one_per_person"
_BY_POST = "ix_post_reactions_post_id"
_BY_USER = "ix_post_reactions_user_id"


def upgrade() -> None:
    op.create_table(
        _REACTIONS,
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
        # Quien apoya. NOT NULL: sin identidad no se puede sostener el UNIQUE ni retirar el apoyo.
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
        sa.UniqueConstraint("post_id", "user_id", name=_ONE_PER_PERSON),
    )

    # El feed y la ficha leen el contador por publicacion; el perfil puede leer lo que apoyo alguien.
    op.create_index(_BY_POST, _REACTIONS, ["post_id"])
    op.create_index(_BY_USER, _REACTIONS, ["user_id"])


def downgrade() -> None:
    op.drop_index(_BY_USER, table_name=_REACTIONS)
    op.drop_index(_BY_POST, table_name=_REACTIONS)
    op.drop_table(_REACTIONS)
