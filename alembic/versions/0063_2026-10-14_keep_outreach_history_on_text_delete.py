"""El historial de difusion sobrevive a borrar un texto

Slice 6 de comida-justa: docs/features/commerce/030-2026-10-04-difusion-en-grupos.md

POR QUE NO SE BORRA CON EL TEXTO
───────────────────────────────────────────────────────────────────────────────
`outreach_publications` es la memoria de cada grupo: cuando se publico ahi por
ultima vez (su turno), cuantas publicaciones van hoy (el tope del dia) y cual
fue la ultima (la pausa). Con `ON DELETE CASCADE`, borrar un texto viejo se
llevaba esas fechas, y los grupos donde se habia publicado volvian a ofrecerse
como nunca publicados: justo lo que el ritmo existe para evitar, porque
Facebook castiga publicar demasiado seguido en el mismo grupo.

Ahora `outreach_text_id` admite nulo y la llave es `ON DELETE SET NULL`: el
texto se va y sus fechas se quedan. Borrar un grupo sigue borrando su historial
(`channel_id` no cambia): sin el grupo, su turno ya no le sirve a nadie, y asi
las pruebas de la web, que borran sus grupos al terminar, no dejan fechas
sueltas contando en el tope del dia.

DOWNGRADE
───────────────────────────────────────────────────────────────────────────────
Vuelve a `NOT NULL` y `CASCADE`, y para poder hacerlo borra el historial que ya
no tiene texto: las publicaciones de los textos borrados mientras regia esta
migracion.

Revision ID: 0063_2026_10_14
Revises: 0062_2026_10_13
Create Date: 2026-10-14

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0063_2026_10_14"
down_revision: str | None = "0062_2026_10_13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PUBLICATIONS = "outreach_publications"
_TEXTS = "outreach_texts"
_TEXT_FK = "outreach_publications_outreach_text_id_fkey"


def _text_key(ondelete: str) -> None:
    op.create_foreign_key(
        _TEXT_FK,
        _PUBLICATIONS,
        _TEXTS,
        ["outreach_text_id"],
        ["id"],
        ondelete=ondelete,
    )


def upgrade() -> None:
    op.drop_constraint(_TEXT_FK, _PUBLICATIONS, type_="foreignkey")
    op.alter_column(
        _PUBLICATIONS,
        "outreach_text_id",
        existing_type=sa.UUID(as_uuid=True),
        nullable=True,
    )
    _text_key("SET NULL")


def downgrade() -> None:
    op.execute(f"DELETE FROM {_PUBLICATIONS} WHERE outreach_text_id IS NULL")
    op.drop_constraint(_TEXT_FK, _PUBLICATIONS, type_="foreignkey")
    op.alter_column(
        _PUBLICATIONS,
        "outreach_text_id",
        existing_type=sa.UUID(as_uuid=True),
        nullable=False,
    )
    _text_key("CASCADE")
