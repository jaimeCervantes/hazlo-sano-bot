"""Quien practica que, desde donde y desde cuando

Slice 4 de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

LA CUARTA LEY
───────────────────────────────────────────────────────────────────────────────
De las cuatro que este producto se comprometió a seguir, el catálogo cubría tres
desde la 0051: obvio (el ancla), atractivo (la identidad del pilar), fácil (la
versión mínima). Faltaba la cuarta —satisfactorio—, que empieza aquí: una
práctica que no se puede adoptar es una lista de deseos.

UNA SOLA TABLA PARA LOS DOS CANALES
───────────────────────────────────────────────────────────────────────────────
`public.users` ya es una sola tabla para el sitio y para el bot: de sus 21
usuarios, 15 tienen `email` (entraron por la web) y 6 sólo `external_id` (su id
de Telegram). Por eso `user_practices.user_id` no necesita nada especial para
servir a los dos, y empezar una práctica por chat y verla en el sitio es un
INSERT, no un modelo nuevo.

`source` GUARDA POR DONDE ENTRO, NO A QUIEN PERTENECE
───────────────────────────────────────────────────────────────────────────────
Es información de producto, no una partición: sirve para saber si el chat sirve
de puerta de entrada. La fila es de la persona y se ve igual desde los dos lados;
nada filtra por `source`.

Nace con CHECK sobre los tres canales que el backend ya conoce
(`message.MessageChannel`). Si mañana entra otro, es una línea.

POR QUE `stopped_at` Y NO UN BORRADO
───────────────────────────────────────────────────────────────────────────────
Dejar una práctica no es un error que corregir: es información. Alguien que
empezó tres y sostiene una está diciendo algo que un DELETE borraría, y el día que
vuelva —que es lo que este producto premia por encima de todo— se querrá saber
que ya la había empezado antes.

Volver reabre la misma fila poniendo `stopped_at` en nulo; no crea una segunda.
De ahí que la clave primaria sea (user_id, practice_id) y no un uuid.

PRIVADA POR OMISION
───────────────────────────────────────────────────────────────────────────────
`sharing_enabled` nace en `false`, igual que `habit_challenge_progress`. Aparecer
con nombre en una pantalla pública es una decisión, no un efecto secundario de
practicar — la misma regla que ya siguen las celebraciones y la tabla del jardín.

QUE NO HACE ESTA MIGRACION
───────────────────────────────────────────────────────────────────────────────
No cuenta repeticiones. Adoptar una práctica y practicarla un día son dos cosas, y
la segunda ya tiene su tabla: `habit_repetitions`, con su índice único por
persona, reto y fecha, que es lo que impone **un aporte por pilar y por día**.
Que el catálogo escriba ahí es la siguiente entrega, y es una decisión de producto
—marcar una práctica de sueño cuenta como haber practicado el pilar del sueño—
que merece decidirse aparte y no colarse en una migración.

Tampoco toca `habit_challenge_progress` ni sus 9 inscripciones reales.

Revision ID: 0053_2026_09_05
Revises: 0052_2026_09_05
Create Date: 2026-09-05

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0053_2026_09_05"
down_revision: str | None = "0052_2026_09_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_USER_PRACTICES = "user_practices"

_KNOWN_SOURCES = ("web", "telegram", "whatsapp")


def upgrade() -> None:
    op.create_table(
        _USER_PRACTICES,
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "practice_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("practices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("stopped_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "sharing_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("source", sa.Text(), nullable=False, server_default=sa.text("'web'")),
        sa.PrimaryKeyConstraint("user_id", "practice_id"),
        sa.CheckConstraint(
            "source IN (" + ", ".join(f"'{value}'" for value in _KNOWN_SOURCES) + ")",
            name="user_practices_known_source",
        ),
        # Dejar algo no puede ser anterior a empezarlo. Es lo único que la base puede
        # afirmar por su cuenta sobre estas dos fechas.
        sa.CheckConstraint(
            "stopped_at IS NULL OR stopped_at >= started_at",
            name="user_practices_stopped_after_started",
        ),
    )

    # Las dos preguntas que se le hacen a esta tabla: «qué practica esta persona» —el índice
    # implícito de la PK ya la responde— y «quién practica esto», que es la del muro comunitario
    # y la que no tendría índice sin esta línea.
    op.create_index(
        "ix_user_practices_practice",
        _USER_PRACTICES,
        ["practice_id"],
        postgresql_where=sa.text("stopped_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table(_USER_PRACTICES)
