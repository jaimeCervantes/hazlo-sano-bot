"""Pies compartidos y versiones de los textos de difusion

Slice 5 de comida-justa: docs/features/commerce/030-2026-10-04-difusion-en-grupos.md

EL PIE SE ESCRIBE UNA VEZ
───────────────────────────────────────────────────────────────────────────────
El bloque de contacto (ubicacion, WhatsApp, bot, pilares) se repetia al final
de cada texto: cambiar el WhatsApp obligaba a editarlos todos. `outreach_footers`
lo guarda una vez y `outreach_texts.footer_id` dice cual lleva cada texto.

Es un registro propio y no un ajuste global a proposito: cada texto elige el
suyo (otra marca, otro pie), y las pruebas de la web crean los suyos sin tocar
nunca el de verdad en esta base compartida. Borrar un pie deja a sus textos sin
pie (`ON DELETE SET NULL`), no los borra.

LAS VERSIONES SE TURNAN
───────────────────────────────────────────────────────────────────────────────
Facebook ve el mismo texto pegado en varios grupos el mismo dia. Un texto puede
tener otras versiones de lo que va antes de la lista; `outreach_texts.opening`
sigue siendo la primera y `outreach_text_versions` guarda las demas, en orden.
A que grupo le toca cual lo decide la web, por dia y por grupo: aqui no se
guarda ningun turno.

Revision ID: 0062_2026_10_13
Revises: 0061_2026_10_13
Create Date: 2026-10-13

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0062_2026_10_13"
down_revision: str | None = "0061_2026_10_13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FOOTERS = "outreach_footers"
_TEXTS = "outreach_texts"
_VERSIONS = "outreach_text_versions"
_FOOTER_FK = "outreach_texts_footer_id_fkey"
_VERSIONS_BY_TEXT = "ix_outreach_text_versions_text_id"
_TEXTS_BY_FOOTER = "ix_outreach_texts_footer_id"


def upgrade() -> None:
    op.create_table(
        _FOOTERS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Nombre interno ("Hazlo Sano"). Nunca se publica: sirve para elegirlo.
        sa.Column("name", sa.Text(), nullable=False),
        # Lo que se pega al final de cada texto que lo lleva, tal cual se escribio.
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Lo escribe la web al guardar; no hay trigger.
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # Nulable: un texto puede no llevar pie, y los que ya existen arrancan sin uno.
    op.add_column(_TEXTS, sa.Column("footer_id", sa.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(_FOOTER_FK, _TEXTS, _FOOTERS, ["footer_id"], ["id"], ondelete="SET NULL")
    op.create_index(_TEXTS_BY_FOOTER, _TEXTS, ["footer_id"])

    op.create_table(
        _VERSIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "outreach_text_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_TEXTS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Otra forma de decir lo que va antes de la lista; la primera sigue en `outreach_texts.opening`.
        sa.Column("opening", sa.Text(), nullable=False),
        # Orden de las versiones: la 2, la 3...
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_index(_VERSIONS_BY_TEXT, _VERSIONS, ["outreach_text_id"])


def downgrade() -> None:
    op.drop_index(_VERSIONS_BY_TEXT, table_name=_VERSIONS)
    op.drop_table(_VERSIONS)
    op.drop_index(_TEXTS_BY_FOOTER, table_name=_TEXTS)
    op.drop_constraint(_FOOTER_FK, _TEXTS, type_="foreignkey")
    op.drop_column(_TEXTS, "footer_id")
    op.drop_table(_FOOTERS)
