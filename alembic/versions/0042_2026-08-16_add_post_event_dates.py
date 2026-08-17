"""Cuándo ocurre una publicación

Slice 1 de docs/features/cuatro-pilares-vivos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Tres de los cuatro pilares son decorativos. `movimiento_y_ejercicio`,
`mente_y_espiritu` y `sueno_y_descanso` existen como categorías de nivel 1,
están activos, tienen su página — y CERO publicaciones. Las 15 publicaciones
categorizadas cuelgan todas de `alimentacion`.

El motivo es que toda la maquinaria del sitio sirve para vender mercancía:
precio, procedencia, disponibilidad, carrito, pedidos. Un grupo que corre, un
taller de sueño o una meditación no tienen dónde vivir. Lo único que pueden
hacer es escribir un texto, y un texto no sabe decir CUÁNDO: `posts` solo tiene
`created_at`, así que "sábado 6:00 en el kiosco" se escribe en el cuerpo, se
hunde en un feed ordenado por reciente, y el domingo sigue anunciando el sábado.

Estas dos columnas son lo único que falta para que exista algo publicable que
no sea mercancía.

NULLABLE, Y NO ES UN DESCUIDO
───────────────────────────────────────────────────────────────────────────────
Solo un `evento` las usa. Las 27 publicaciones de hoy —17 productos y 10
anuncios— no tienen fecha y no deben tenerla: inventarles una sería afirmar que
ocurrieron a una hora. Que sean nulas es lo que hace que aplicar esto no cambie
absolutamente nada de lo que ya existe.

Que un evento SÍ necesite `starts_at` es una regla del tipo, y vive donde ya
viven las otras reglas por tipo (`PostValidator.validateKindAndOrigin`, que hoy
exige precio y procedencia a un `producto` y no le pide nada a un `anuncio`).
No es un `CHECK`: la base no sabe qué es un `evento`, y ponerlo aquí obligaría a
migrar cada vez que un tipo cambie de reglas.

EL TIPO NO CUESTA MIGRACIÓN
───────────────────────────────────────────────────────────────────────────────
`posts.kind` es `text` SIN `CHECK` —los únicos dos checks de la tabla son el de
sub-categoría y el de moderación de la 0040—, así que sumar `evento` a la
allowlist es una línea en el dominio del sitio. Lo caro nunca fue el tipo, es el
dato que el tipo necesita, y es esto.

`ends_at` EXISTE PARA QUE "YA PASÓ" NO SEA MENTIRA
───────────────────────────────────────────────────────────────────────────────
Una rodada de 6:00 a 8:00 no está "pasada" a las 7:00 — está ocurriendo, que es
justo cuando alguien mira el móvil para ver si todavía llega. Con las dos
columnas el dominio distingue tres estados (próximo, en curso, pasado) y los
deriva del reloj, sin ninguna bandera que alguien tenga que apagar.

Sin `ends_at` un evento caduca en su hora de inicio. Se prefirió eso a
inventarle una duración por omisión, que sería adivinar cuánto dura una cosa que
no sabemos qué es.

SIN ÍNDICE, DE MOMENTO
───────────────────────────────────────────────────────────────────────────────
Hoy hay 27 publicaciones y cero eventos. Un índice sobre `starts_at` se
justificará el día que alguna consulta ordene o filtre por fecha sobre un
volumen que lo note; hoy sería adivinar por qué columna y en qué orden. El
`idx_posts_created_at` que ya existe sigue sirviendo al feed.

Revision ID: 0042_2026_08_16
Revises: 0041_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0042_2026_08_16"
down_revision: str | None = "0041_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_STARTS = "starts_at"
_ENDS = "ends_at"
_ORDER_CHECK = "posts_event_ends_after_it_starts"


def upgrade() -> None:
    # Cuándo empieza. Nula en todo lo que no es un evento, que hoy es todo.
    op.add_column(
        _POSTS,
        sa.Column(_STARTS, sa.TIMESTAMP(timezone=True), nullable=True),
    )

    # Cuándo termina. Nula también en un evento que no lo declara: entonces
    # caduca en su hora de inicio.
    op.add_column(
        _POSTS,
        sa.Column(_ENDS, sa.TIMESTAMP(timezone=True), nullable=True),
    )

    # Lo único que la base SÍ puede afirmar sin saber qué es un evento: que si
    # hay las dos, la de fin no puede ir antes que la de inicio. Un rango al
    # revés no es una regla de negocio discutible, es un dato roto.
    op.create_check_constraint(
        _ORDER_CHECK,
        _POSTS,
        f"{_ENDS} IS NULL OR {_STARTS} IS NULL OR {_ENDS} >= {_STARTS}",
    )


def downgrade() -> None:
    op.drop_constraint(_ORDER_CHECK, _POSTS, type_="check")
    op.drop_column(_POSTS, _ENDS)
    op.drop_column(_POSTS, _STARTS)
