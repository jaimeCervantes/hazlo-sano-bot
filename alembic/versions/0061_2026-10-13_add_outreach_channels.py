"""Grupos de difusion y donde quedo publicado cada texto

Slice 3 de comida-justa: docs/features/commerce/030-2026-10-04-difusion-en-grupos.md

LOS GRUPOS SON DATOS, NO CODIGO
───────────────────────────────────────────────────────────────────────────────
`outreach_channels` guarda los grupos de Facebook donde publica la tienda: su
nombre, su direccion, su formato y cada cuantos dias acepta una publicacion de
la misma persona. El formato es una lista cerrada que vive en la web
(`post` = grupo normal, texto libre; `listing` = grupo de compraventa, con
titulo, precio y descripcion): sin CHECK, como `posts.kind`, para que sumar un
formato no cueste una migracion.

EL HISTORIAL ES LO QUE EVITA EL BLOQUEO
───────────────────────────────────────────────────────────────────────────────
`outreach_publications` dice que texto se publico en que grupo y cuando. Nada
lo escribe solo: lo marca la persona despues de publicar, incluidos los grupos
que eligio en el selector "mas grupos" de Facebook. Con eso la web sabe a que
grupos ya les toca y a cuales todavia no.

`post_id` dice que producto se vendio suelto en un grupo de compraventa; nulo
es la linea entera en un grupo normal. Borrar el texto, el grupo o el producto
borra su historial: un registro de algo que ya no existe no ayuda a decidir
nada.

Revision ID: 0061_2026_10_13
Revises: 0060_2026_10_13
Create Date: 2026-10-13

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0061_2026_10_13"
down_revision: str | None = "0060_2026_10_13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHANNELS = "outreach_channels"
_PUBLICATIONS = "outreach_publications"
_BY_CHANNEL = "ix_outreach_publications_channel_published"
_BY_TEXT = "ix_outreach_publications_text_id"
_BY_POST = "ix_outreach_publications_post_id"


def upgrade() -> None:
    op.create_table(
        _CHANNELS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Como lo reconoce quien publica ("Compra Venta Orizaba").
        sa.Column("name", sa.Text(), nullable=False),
        # La direccion del grupo; la web la abre en otra pestana.
        sa.Column("url", sa.Text(), nullable=False),
        # `post` | `listing`. La lista vive en la web: sin CHECK, como `posts.kind`.
        sa.Column("format", sa.Text(), nullable=False),
        # Cada cuantos dias acepta una publicacion de la misma persona. 0 = sin limite.
        sa.Column(
            "min_days_between",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("7"),
        ),
        # Las reglas del grupo, tal cual las escribio quien publica ("solo sabados").
        sa.Column("notes", sa.Text(), nullable=False, server_default=sa.text("''")),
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

    op.create_table(
        _PUBLICATIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "outreach_text_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("outreach_texts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "channel_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_CHANNELS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # El producto vendido suelto en un grupo de compraventa; nulo = la linea entera.
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "published_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # "Cuando fue la ultima vez en este grupo" es la pregunta del ritmo: por grupo y de lo mas nuevo.
    op.create_index(_BY_CHANNEL, _PUBLICATIONS, ["channel_id", sa.text("published_at DESC")])
    op.create_index(_BY_TEXT, _PUBLICATIONS, ["outreach_text_id"])
    # Para el borrado en cascada desde `posts`.
    op.create_index(_BY_POST, _PUBLICATIONS, ["post_id"])


def downgrade() -> None:
    op.drop_index(_BY_POST, table_name=_PUBLICATIONS)
    op.drop_index(_BY_TEXT, table_name=_PUBLICATIONS)
    op.drop_index(_BY_CHANNEL, table_name=_PUBLICATIONS)
    op.drop_table(_PUBLICATIONS)
    op.drop_table(_CHANNELS)
