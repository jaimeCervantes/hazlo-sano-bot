"""Pedidos del sitio, con sus renglones y su proceso

Slice 2 de docs/features/pedidos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
El slice 1 dejó el carrito funcionando: se juntan productos y se confirma el pedido
por WhatsApp. Pero no queda registro de nada. El vendedor no tiene dónde ver lo que
le pidieron ni en qué va cada cosa, y nadie puede contestar cuántos pedidos hay ni
cuántos se caen antes de entregarse — que es justo el número con el que se decide si
el pago en línea vale la pena.

Inventario del 2026-08-09: 21 usuarios, 1 tienda, 13 productos con precio y CERO
pedidos de cualquier tipo. O sea que estas dos tablas nacen vacías y el panel del
vendedor estará en blanco el día que salga.

POR QUÉ NO SE REUSA `orders`
───────────────────────────────────────────────────────────────────────────────
Parecía la tabla obvia: existe, está vacía y su enum `orderstatus` ya describe el
proceso entero. Pero `orders` NO es un pedido, es el CARRITO del bot, y es código
vivo — `PostgresOrderRepository` está inyectado en `api/dependencies.py` y en el
orquestador de mensajes.

`OrderUseCases.handle_order_intent` crea la fila con `status=DRAFT` ANTES de saber
qué se pide, y va apilando artículos dentro del JSON de `items` conforme avanza la
conversación. Consecuencias, las dos verificadas contra ese código:

  · `orders.seller_id NOT NULL` sería imposible: cuando el bot crea la fila todavía
    no hay vendedor que poner. El primer «quiero pedir algo» por WhatsApp reventaría.
  · `orders.items` es carga viva, no un resto. Normalizar los renglones aparte
    dejaría al sitio escribiendo `[]` —una mentira— o duplicando cada renglón.

Así que el bot se queda con su tabla, intacta, y el sitio estrena la suya. Tampoco
había nada que unificar: las filas del bot son carritos a medio hacer, no pedidos.

El nombre es `customer_orders` y no `site_orders` a propósito: el canal por el que
entra un pedido no debería estar en el nombre de la tabla. El día que el bot deje de
armar carritos y llegue a colocar un pedido de verdad, escribe aquí.

UN PEDIDO ES DE UN VENDEDOR; `checkout_id` LOS VUELVE A JUNTAR
───────────────────────────────────────────────────────────────────────────────
El carrito del comprador puede llevar productos de varias tiendas, pero cada tienda
acepta, prepara y entrega por su cuenta: un pedido con dos vendedores no tendría a
quién pedírsele ni quién lo diera por entregado. Confirmar un carrito con N tiendas
produce N filas aquí, y las N comparten `checkout_id`.

Hoy N es SIEMPRE 1, porque hay una sola tienda en la base. Se guarda igual, porque
es la columna que permitirá decir «de esta misma compra» cuando haya dos, y es a lo
que apuntará un pago que cubra varias tiendas. Añadirla después costaría otra
migración sobre una tabla ya con datos; ahora cuesta una línea.

EL PRECIO SE CONGELA EN EL RENGLÓN
───────────────────────────────────────────────────────────────────────────────
`unit_price` y `title` son COPIAS del momento en que se pidió, no referencias a la
publicación. Si el vendedor sube el precio o corrige el título mañana, el pedido de
ayer sigue diciendo lo que se acordó. Sin esto no hay histórico creíble ni
reclamación posible, y un pago que cuadre es imposible.

`unit_price` es `numeric` como `posts.price`, no `double precision` como el `total`
de la tabla del bot: el dinero no se guarda en flotante.

Y por eso mismo `post_id` es NULLABLE con `ON DELETE SET NULL`. Si la publicación
desaparece, el renglón NO debe irse con ella: `title` y `unit_price` ya dicen qué se
vendió y a cuánto. Con `RESTRICT` el histórico bloquearía para siempre el borrado de
cualquier producto que alguien haya pedido una vez.

No hay columna `total` en la cabecera. Se suma de los renglones, que son la única
verdad; una copia denormalizada solo puede desincronizarse.

EL ENUM YA EXISTE Y NO SE TOCA
───────────────────────────────────────────────────────────────────────────────
`orderstatus` (DRAFT, PENDING, CONFIRMED, PAID, PREPARING, DELIVERED, CANCELLED) lo
creó el bot y lo sigue usando. Aquí se REFERENCIA con `create_type=False`; crearlo
otra vez fallaría, y crear uno paralelo dejaría dos enums que dicen lo mismo.

El sitio solo transita PENDING → CONFIRMED → PREPARING → DELIVERED, con CANCELLED
desde cualquier punto menos el último. `DRAFT` es del carrito del bot y `PAID` espera
al pago en línea. Qué transición es válida lo decide el dominio de la web
(`src/domain/order/order.ts`), no un CHECK: son reglas de negocio que van a cambiar y
que necesitan dar un mensaje entendible, no una violación de constraint.

Revision ID: 0032_2026_08_09
Revises: 0031_2026_08_09
Create Date: 2026-08-09

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0032_2026_08_09"
down_revision: str | None = "0031_2026_08_09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORDERS = "customer_orders"
_ITEMS = "customer_order_items"

# `create_type=False`: el tipo ya existe en la base desde que el bot creó `orders`.
_ORDER_STATUS = postgresql.ENUM(
    "DRAFT",
    "PENDING",
    "CONFIRMED",
    "PAID",
    "PREPARING",
    "DELIVERED",
    "CANCELLED",
    name="orderstatus",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        _ORDERS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Los N pedidos nacidos de un mismo carrito lo comparten. Hoy N siempre es 1.
        sa.Column("checkout_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "seller_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id"),
            nullable=False,
        ),
        # `text` porque `users.id` lo es desde la unificación para NextAuth (migración 0020).
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _ORDER_STATUS,
            nullable=False,
            server_default=sa.text("'PENDING'::orderstatus"),
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Desde cuándo está en el estado en que está: es lo que el vendedor necesita ver.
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
            "order_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_ORDERS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Nullable a propósito: si la publicación se borra, el renglón sobrevive con su copia.
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("unit_price", sa.Numeric(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="customer_order_items_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="customer_order_items_price_not_negative"),
    )

    # El panel del vendedor: sus pedidos, del más reciente al más viejo.
    op.create_index(
        "ix_customer_orders_seller",
        _ORDERS,
        ["seller_id", sa.text("created_at DESC")],
    )
    # Los pedidos de quien compró (slice 3), leídos igual.
    op.create_index(
        "ix_customer_orders_user",
        _ORDERS,
        ["user_id", sa.text("created_at DESC")],
    )
    op.create_index("ix_customer_orders_checkout", _ORDERS, ["checkout_id"])
    op.create_index("ix_customer_order_items_order", _ITEMS, ["order_id"])


def downgrade() -> None:
    # Primero los renglones: su FK apunta a la cabecera.
    op.drop_table(_ITEMS)
    op.drop_table(_ORDERS)
    # El enum `orderstatus` NO se toca: es del bot y `orders` sigue usándolo.
