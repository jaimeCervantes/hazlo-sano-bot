"""Textos de difusion: lo que se publica en grupos de Facebook

Slice 1 de comida-justa: docs/features/commerce/030-2026-10-04-difusion-en-grupos.md

SOLO LO QUE ESTA AQUI SE PUBLICA
───────────────────────────────────────────────────────────────────────────────
Un texto de difusion es lo que el administrador escribio una vez para una linea
de productos ("Masa madre"): un texto antes de la lista de precios y otro despues.
Vive en su propia tabla a proposito. La descripcion del producto en el sitio
(`post_translations.content`) no se usa ni se toca, aunque hoy la de los panes
empiece igual: son dos textos con dos lectores distintos.

LA LISTA NO SE GUARDA ESCRITA
───────────────────────────────────────────────────────────────────────────────
`outreach_text_items` no copia precios ni existencias. Guarda que producto va, con
que etiqueta corta ("Natural", no "Pan de Masa Madre Natural"), que emoji y en que
orden. La web arma la lista con el precio y la disponibilidad de `posts` cada vez
que se abre: un precio guardado aqui seria un precio viejo esperando a publicarse.

UN PRODUCTO, UNA VEZ POR TEXTO
───────────────────────────────────────────────────────────────────────────────
`UNIQUE(outreach_text_id, post_id)`: el mismo pan dos veces seria una etiqueta
repetida en su renglon. Borrar el producto o el texto arrastra sus renglones.

Sin CHECK de vacio ni de longitud: la validacion vive en el dominio de la web, que
sabe decir por que. Sin dueno por vendedor todavia: la herramienta es del
administrador. Cuando la usen los vendedores, otra migracion anade `seller_id`.

Revision ID: 0060_2026_10_13
Revises: 0059_2026_09_26
Create Date: 2026-10-13

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0060_2026_10_13"
down_revision: str | None = "0059_2026_09_26"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TEXTS = "outreach_texts"
_ITEMS = "outreach_text_items"
_ONE_PER_TEXT = "outreach_text_items_one_per_text"
_BY_POST = "ix_outreach_text_items_post_id"


def upgrade() -> None:
    op.create_table(
        _TEXTS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Nombre interno ("Masa madre"). Nunca se publica: sirve para encontrar el texto.
        sa.Column("name", sa.Text(), nullable=False),
        # Lo que va antes y despues de la lista, tal cual se escribio.
        sa.Column("opening", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("closing", sa.Text(), nullable=False, server_default=sa.text("''")),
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
        _ITEMS,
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
        # Si el producto se borra, deja de estar en la lista.
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Etiqueta corta del renglon ("Natural").
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("emoji", sa.Text(), nullable=True),
        # Orden en que se agregaron: decide el orden de las etiquetas dentro de un renglon.
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("outreach_text_id", "post_id", name=_ONE_PER_TEXT),
    )

    # El indice del UNIQUE ya sirve para leer los renglones de un texto; este sirve al borrado en
    # cascada desde `posts`, que de otro modo recorreria la tabla entera por cada producto borrado.
    op.create_index(_BY_POST, _ITEMS, ["post_id"])


def downgrade() -> None:
    op.drop_index(_BY_POST, table_name=_ITEMS)
    op.drop_table(_ITEMS)
    op.drop_table(_TEXTS)
