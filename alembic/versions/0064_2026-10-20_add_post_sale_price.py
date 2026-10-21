"""Precio de promocion en las publicaciones

Slice 1 de comida-justa: docs/features/commerce/031-2026-10-20-promociones.md

QUE AGREGA
───────────────────────────────────────────────────────────────────────────────
- `sale_price` (numeric, nulo): el precio rebajado. Nulo = sin promocion.
  `numeric` como `price`: el dinero no se guarda en flotante.
- `sale_ends_at` (timestamptz, nulo): cuando se apaga la promocion. Nulo = dura
  hasta que el vendedor la quite. Nadie la apaga: la web compara contra la
  hora al leer, asi que una promocion vencida simplemente deja de aplicarse.

Sin relleno: ninguna publicacion de hoy esta en promocion.

LO QUE LA BASE AFIRMA POR SU CUENTA
───────────────────────────────────────────────────────────────────────────────
Que la rebaja sea positiva y menor que el precio normal: si no es menor, no es
rebaja, y un precio tachado igual o menor al cobrado engana al comprador. Ambos
valores viven en la misma fila, asi que el CHECK no queda viejo si cambia
`price` (un UPDATE que lo violara falla). Que la fecha de fin sin precio
rebajado no tenga sentido es regla del dominio, como la fecha de un evento.

El indice parcial sirve al filtro "En promocion": solo indexa las pocas filas
con rebaja.

Revision ID: 0064_2026_10_20
Revises: 0063_2026_10_14
Create Date: 2026-10-20

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0064_2026_10_20"
down_revision: str | None = "0063_2026_10_14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_SALE_PRICE = "sale_price"
_SALE_ENDS_AT = "sale_ends_at"

_SALE_BELOW_PRICE = "posts_sale_price_below_price"
_ON_SALE_INDEX = "posts_on_sale_idx"


def upgrade() -> None:
    op.add_column(_POSTS, sa.Column(_SALE_PRICE, sa.Numeric(), nullable=True))
    op.add_column(
        _POSTS,
        sa.Column(_SALE_ENDS_AT, sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        _SALE_BELOW_PRICE,
        _POSTS,
        sa.text(f"{_SALE_PRICE} IS NULL OR ({_SALE_PRICE} > 0 AND {_SALE_PRICE} < price)"),
    )
    op.create_index(
        _ON_SALE_INDEX,
        _POSTS,
        [_SALE_ENDS_AT],
        postgresql_where=sa.text(f"{_SALE_PRICE} IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(_ON_SALE_INDEX, table_name=_POSTS)
    op.drop_constraint(_SALE_BELOW_PRICE, _POSTS, type_="check")
    op.drop_column(_POSTS, _SALE_ENDS_AT)
    op.drop_column(_POSTS, _SALE_PRICE)
