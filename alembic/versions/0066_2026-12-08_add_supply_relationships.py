"""Relaciones de surtido entre tiendas, y quien surte cada producto

Slices 1 y 4 de comida-justa:
docs/features/commerce/033-2026-12-02-entregas-en-consignacion.md

QUE AGREGA
───────────────────────────────────────────────────────────────────────────────
- `supply_relationships`: una tienda le surte a otra. La empieza cualquiera de
  las dos (la tienda pide surtido, o el proveedor ofrece surtir) y la contesta
  la otra. Aceptada, es el permiso para todo lo demas: marcar que productos
  surte, ver sus existencias, publicar desde la publicacion de la otra y
  registrar entregas.
- `posts.supplier_id` (uuid, nulo) -> `sellers.id`: la tienda que le surte este
  producto a la tienda que lo vende (`posts.seller_id`). Nulo = nadie se lo
  surte, que es como quedan todas las publicaciones de hoy sin tocar una fila.
  La web no la usa hasta su slice 4; va aqui para aplicar una sola migracion.

Proveedor y punto de venta no son tipos de tienda: son los dos extremos de la
relacion. La misma tienda puede surtir a otra y a la vez vender lo que le surte
una tercera, asi que `sellers` no cambia. Es un dato generico de comercio
(cualquier giro tiene proveedores), no algo de este negocio.

LA RELACION ES DE LAS TIENDAS, NO DE LAS PERSONAS
───────────────────────────────────────────────────────────────────────────────
Si se borra una de las dos tiendas, la relacion se va con ella (`CASCADE`): no
queda nadie de ese lado. Si se borra la cuenta que la pidio o la contesto, la
relacion se queda y solo pierde el dato de quien (`SET NULL`), igual que
`practices.author_user_id`: una tienda puede cambiar de dueno sin perder a sus
proveedores. Por eso `requested_by` y `decided_by` aceptan nulo, aunque la web
siempre los escribe.

UNA SOLICITUD RECHAZADA SE PUEDE VOLVER A MANDAR
───────────────────────────────────────────────────────────────────────────────
No se crea otra fila: la misma vuelve a `pending`, con quien la mando ahora y
cuando, y sin decision. Por eso basta un `UNIQUE (supplier_id, retailer_id)`
para que entre dos tiendas, en ese sentido, haya una sola relacion: si las dos
se mandan solicitud, la segunda no se duplica y la web pide contestar la que
ya existe. El sentido contrario (que la tienda B surta a la A) es otra relacion.

LO QUE LA BASE AFIRMA POR SU CUENTA
───────────────────────────────────────────────────────────────────────────────
- Ninguna tienda se surte sola: ni en la relacion ni en el producto.
- `status` e `initiated_by` solo toman los valores de sus listas cerradas, que
  en la web viven en un solo archivo del dominio, como `moderation_status`.
- Pendiente es no decidida: una relacion `pending` no tiene `decided_at`, y una
  `accepted` o `rejected` si. Se mira la fecha y no `decided_by`, porque esa
  puede quedar nula si se borra la cuenta.
- Una publicacion sin tienda no tiene proveedor.

Lo demas vive en el dominio de la web, que sabe decir por que: que contesta el
lado que no la empezo, que solo se le pide a una tienda con dueno, que solo un
`producto` lleva proveedor, y que el proveedor de un producto tenga la relacion
aceptada con su tienda (la base no puede, porque depende del estado).

Si la tienda proveedora se borra, el producto se queda y pierde el dato
(`ON DELETE SET NULL`): lo que se vende no desaparece porque se fue quien lo
surtia.

INDICES
───────────────────────────────────────────────────────────────────────────────
El `UNIQUE` ya indexa por `supplier_id` primero: sirve a "las tiendas que
surto". `ix_supply_relationships_retailer_id` sirve a "mis proveedores". El
indice parcial de `posts.supplier_id` sirve a "mis productos en otras tiendas"
y solo indexa las filas que tienen proveedor.

Revision ID: 0066_2026_12_08
Revises: 0065_2026_10_21
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0066_2026_12_08"
down_revision: str | None = "0065_2026_10_21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RELATIONSHIPS = "supply_relationships"
_KNOWN_STATUSES = ("pending", "accepted", "rejected")
_KNOWN_SIDES = ("retailer", "supplier")
_BY_RETAILER = "ix_supply_relationships_retailer_id"

_POSTS = "posts"
_SUPPLIER = "supplier_id"
_SUPPLIER_FK = "posts_supplier_id_fkey"
_SUPPLIER_NOT_SELF = "posts_supplier_not_own_store"
_SUPPLIER_INDEX = "ix_posts_supplier_id"


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        _RELATIONSHIPS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # La tienda que surte.
        sa.Column(
            "supplier_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # El punto de venta: la tienda que vende lo que le surten.
        sa.Column(
            "retailer_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'pending'")),
        # Que lado la empezo. Contesta el otro.
        sa.Column("initiated_by", sa.Text(), nullable=False),
        # La cuenta duena del lado que la empezo.
        sa.Column(
            "requested_by",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "requested_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # La cuenta duena del otro lado. Nulos los dos mientras espera.
        sa.Column(
            "decided_by",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "supplier_id",
            "retailer_id",
            name="supply_relationships_one_per_pair",
        ),
        sa.CheckConstraint(
            "supplier_id <> retailer_id",
            name="supply_relationships_not_own_store",
        ),
        sa.CheckConstraint(
            f"status IN ({_quoted(_KNOWN_STATUSES)})",
            name="supply_relationships_known_status",
        ),
        sa.CheckConstraint(
            f"initiated_by IN ({_quoted(_KNOWN_SIDES)})",
            name="supply_relationships_known_side",
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)",
            name="supply_relationships_decided_has_date",
        ),
    )
    op.create_index(_BY_RETAILER, _RELATIONSHIPS, ["retailer_id"])

    op.add_column(_POSTS, sa.Column(_SUPPLIER, sa.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        _SUPPLIER_FK,
        _POSTS,
        "sellers",
        [_SUPPLIER],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        _SUPPLIER_NOT_SELF,
        _POSTS,
        sa.text(f"{_SUPPLIER} IS NULL OR (seller_id IS NOT NULL AND {_SUPPLIER} <> seller_id)"),
    )
    op.create_index(
        _SUPPLIER_INDEX,
        _POSTS,
        [_SUPPLIER],
        postgresql_where=sa.text(f"{_SUPPLIER} IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(_SUPPLIER_INDEX, table_name=_POSTS)
    op.drop_constraint(_SUPPLIER_NOT_SELF, _POSTS, type_="check")
    op.drop_constraint(_SUPPLIER_FK, _POSTS, type_="foreignkey")
    op.drop_column(_POSTS, _SUPPLIER)
    op.drop_index(_BY_RETAILER, table_name=_RELATIONSHIPS)
    op.drop_table(_RELATIONSHIPS)
