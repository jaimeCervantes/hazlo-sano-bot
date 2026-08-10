"""Guardar el ancho y el alto de cada archivo de una publicación

Slice 1 de docs/features/dimensiones-de-media.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
La web le pasa a `next/image` un `width={1000} height={1000}` FIJO, igual para todas
(`MediaContent.tsx`). Esos dos números son los que fijan la proporción del hueco, así
que toda imagen se declara cuadrada sin serlo, y encima la tarjeta la recorta a 256 px
con `object-cover`.

No es que las dimensiones se lean mal: es que `post_media` no las tiene. Sus columnas
son `id, post_id, url, type, alt, sort_order`.

Medidas las 15 imágenes de la base el 2026-08-08, descargándolas y leyendo su cabecera:

    10 verticales  (nueve a 0.75, una a 0.67)
     5 apaisadas   (1.33)

Es decir, DOS TERCIOS del catálogo son fotos verticales servidas en un cuadro apaisado.
A una de 1200x1600 en una columna de 300 px le tocan 400 px de alto y se enseñan 256:
se tira el 36% de la imagen, y se tira por el centro, que es donde está el producto.

POR QUÉ NULABLES, Y SIN VALOR POR DEFECTO
───────────────────────────────────────────────────────────────────────────────
Un `DEFAULT 1000` sería exactamente la mentira de hoy, pero guardada en la base y por
tanto más difícil de deshacer. `NULL` significa «no lo sabemos», que es la verdad para:

  - los 8 vídeos, cuya medida pediría `ffprobe` y que ya se pintan con 16:9;
  - cualquier archivo que el relleno no consiga medir;
  - todo lo que se publique antes del slice 2, que es el que las captura al subir.

El código de la web distingue el nulo y cae al comportamiento actual, así que esta
migración no cambia nada por sí sola: habilita.

POR QUÉ NO ROMPE A NADIE
───────────────────────────────────────────────────────────────────────────────
`post_media` la leen tres repositorios y ninguno con `SELECT *`: el backend lo hace con
SQL crudo y columnas nombradas (`app/infrastructure/db/repositories/post_product.py`), y
la web con Drizzle, que también las nombra. Dos columnas nulables nuevas no las ve nadie
hasta que alguien las pida.

EL CHECK
───────────────────────────────────────────────────────────────────────────────
Una dimensión que existe tiene que ser positiva. Un `0` no es «no lo sé» —para eso está
`NULL`— y colarse en la web produciría una división por cero al calcular la proporción.
Cada columna se valida por su lado; que estén las dos, o ninguna, lo decide quien escribe:
la web solo usa la proporción cuando tiene las dos, y una sola no da proporción ninguna.

El relleno de las 15 filas existentes NO va aquí. Va en un script aparte
(`scripts/backfill_post_media_dimensions.py`) porque descarga 15 archivos por la red, y
una migración no debe depender de que quince descargas salgan bien.

Revision ID: 0030_2026_08_08
Revises: 0029_2026_08_08
Create Date: 2026-08-08

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0030_2026_08_08"
down_revision: str | None = "0029_2026_08_08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK_NAME = "post_media_dimensions_positive"


def upgrade() -> None:
    op.add_column("post_media", sa.Column("width", sa.Integer(), nullable=True))
    op.add_column("post_media", sa.Column("height", sa.Integer(), nullable=True))

    # Una sentencia por `execute`: asyncpg rechaza varias en una sentencia preparada.
    op.create_check_constraint(
        _CHECK_NAME,
        "post_media",
        "(width IS NULL OR width > 0) AND (height IS NULL OR height > 0)",
    )


def downgrade() -> None:
    op.drop_constraint(_CHECK_NAME, "post_media", type_="check")
    op.drop_column("post_media", "height")
    op.drop_column("post_media", "width")
