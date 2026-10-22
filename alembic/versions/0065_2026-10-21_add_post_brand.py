"""Marca de las publicaciones

Slice 2 de comida-justa: docs/features/commerce/032-2026-10-21-ofertas-en-portada.md

QUE AGREGA
───────────────────────────────────────────────────────────────────────────────
- `brand` (text, nulo): la marca de lo que se vende ("Birdman", "Amarosana").
  Nulo = sin marca, que es lo normal en lo que publica un vecino. Es un dato
  generico de comercio: sirve a cualquier giro, no solo a este.

Para que sirve hoy: agrupar las ofertas del carrusel del inicio por marca, y
filtrar el catalogo por ella. La marca solo aparecia dentro del titulo; el
catalogo del proveedor si la trae (`supplierName`), y el importador de
comida-justa la va a guardar aqui en su `--sync`.

Sin relleno: no hay de donde sacarla con certeza para lo ya publicado; el
siguiente `--sync` del importador la llena.

LO QUE LA BASE AFIRMA POR SU CUENTA
───────────────────────────────────────────────────────────────────────────────
Que no sea una cadena vacia ni solo espacios: "sin marca" se dice con NULL,
asi que agrupar nunca junta productos bajo una marca en blanco.

El indice parcial sobre `lower(brand)` sirve para agrupar y filtrar sin
distinguir mayusculas, y solo indexa las filas que tienen marca.

Revision ID: 0065_2026_10_21
Revises: 0064_2026_10_20
Create Date: 2026-10-21

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0065_2026_10_21"
down_revision: str | None = "0064_2026_10_20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_BRAND = "brand"

_BRAND_NOT_BLANK = "posts_brand_not_blank"
_BRAND_INDEX = "posts_brand_idx"


def upgrade() -> None:
    op.add_column(_POSTS, sa.Column(_BRAND, sa.Text(), nullable=True))
    op.create_check_constraint(
        _BRAND_NOT_BLANK,
        _POSTS,
        sa.text(f"{_BRAND} IS NULL OR length(btrim({_BRAND})) > 0"),
    )
    op.create_index(
        _BRAND_INDEX,
        _POSTS,
        [sa.text(f"lower({_BRAND})")],
        postgresql_where=sa.text(f"{_BRAND} IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(_BRAND_INDEX, table_name=_POSTS)
    op.drop_constraint(_BRAND_NOT_BLANK, _POSTS, type_="check")
    op.drop_column(_POSTS, _BRAND)
