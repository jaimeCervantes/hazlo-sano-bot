"""Existencias por publicación

Slice 1 de comida-justa: docs/features/commerce/004-2026-09-03-inventario-de-existencias.md

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
`posts.is_available` sólo sabe decir sí o no. De los 418 productos del catálogo
hay 4 marcados agotados, todos a mano, y quien vende no sabe cuántas donas le
quedan hasta que ya prometió una que no tiene.

Los pedidos ya servidos —9 pechugas de pollo, 8 donas de chocolate keto, 7
sueros naturales, contados en `customer_order_items`— no descontaron nada de
ningún lado, porque no hay ningún lado donde descontar.

NULL NO ES CERO, Y ESA ES TODA LA MIGRACIÓN
───────────────────────────────────────────────────────────────────────────────
La columna nace nula y **se queda nula en las 420 publicaciones que existen**.

    NULL  →  esta publicación NO lleva inventario. Nadie cuenta nada, y su
             disponibilidad la sigue decidiendo el interruptor manual de
             `is_available`, exactamente como hasta hoy.
    0     →  agotado porque se acabó.
    > 0   →  quedan tantas.

Por eso no hay `server_default` y por eso no hay relleno hacia atrás. Un default
de 0 habría agotado el catálogo entero en el instante de aplicar esto; uno de,
digamos, 10 habría inventado un dato que nadie contó. Llevar inventario es una
decisión que se toma producto por producto, y hasta que alguien la tome la
respuesta honesta es «no sé», que en SQL se escribe NULL.

Es la misma forma que ya tienen `starts_at` (0042), `duration_minutes` (0044) y
las dimensiones de `post_media` (0030): una columna que sólo significa algo en
una parte de las filas es nula en el resto, no cero.

QUÉ PASA CON `is_available`
───────────────────────────────────────────────────────────────────────────────
Nada, aquí. Sigue siendo la columna que leen el sitio, el carrito, la búsqueda,
el JSON-LD y **este backend** para recomendar.

La aplicación la *deriva* cuando la publicación lleva inventario —escribe las
dos en la misma sentencia, `is_available = stock_quantity > 0`— para que quien
ya filtraba por `is_available` no tenga que enterarse de que existe una columna
nueva. Esa regla vive en la aplicación y no en un trigger a propósito: un
trigger la escondería del código que la tiene que explicar, y el día que el
inventario admita reservas la regla cambia.

Lo único que la base afirma es lo que es verdad siempre: no existen unidades
negativas.

POR QUÉ NO HAY TABLA DE MOVIMIENTOS
───────────────────────────────────────────────────────────────────────────────
Un `stock_quantity` dice cuántas quedan, no por qué. La pregunta «¿quién bajó
esto de 12 a 3?» no tiene demanda todavía, y cuando la tenga,
`customer_order_status_changes` (0039) ya sabe qué pedido pasó a CONFIRMED y
cuándo, que es lo que descontará. Una tabla de movimientos que hoy nadie lee
sería una tabla que hay que mantener en cada escritura.

Tampoco hay lotes ni caducidad: «6 hogazas que caducan el viernes» es otro
modelo, con otra tabla y otra entrega.

Revision ID: 0048_2026_09_03
Revises: 0047_2026_08_29
Create Date: 2026-09-03

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0048_2026_09_03"
down_revision: str | None = "0047_2026_08_29"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_STOCK = "stock_quantity"

_NOT_NEGATIVE = "posts_stock_quantity_not_negative"


def upgrade() -> None:
    # Sin `server_default` y sin relleno: ver la cabecera. Nulo significa «no
    # lleva inventario», que es lo que son las 420 publicaciones de hoy.
    op.add_column(_POSTS, sa.Column(_STOCK, sa.Integer(), nullable=True))

    # Lo único que la base puede afirmar por su cuenta. Que sea entero ya lo
    # dice el tipo; que el campo sólo tenga sentido en un `producto` es una
    # regla del tipo de publicación y vive en el dominio, igual que la fecha de
    # un evento (0042) — la base no sabe qué es un producto.
    op.create_check_constraint(
        _NOT_NEGATIVE,
        _POSTS,
        sa.text(f"{_STOCK} IS NULL OR {_STOCK} >= 0"),
    )


def downgrade() -> None:
    op.drop_constraint(_NOT_NEGATIVE, _POSTS, type_="check")
    op.drop_column(_POSTS, _STOCK)
