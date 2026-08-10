"""Seguir a una tienda o a una persona

Slice 1 de docs/features/seguir.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Publicar no tiene consecuencia. Quien publica no acumula nada entre una publicación
y la siguiente, y quien mira no tiene forma de decir «esto me interesa». Las páginas
de tienda y de perfil se sienten vacías porque no hay ninguna señal de que alguien
esté al otro lado.

Inventario del 2026-08-09: 21 usuarios (1 con dirección personal reclamada), 1
tienda y 23 publicaciones. O sea que el contador estará en cero en TODAS las
páginas el día que esto salga; que no se pinte un cero lo decide la web, no la base.

UNA TABLA, DOS DESTINOS
───────────────────────────────────────────────────────────────────────────────
Se sigue a una tienda O a una persona, y hacen falta las dos: una tienda creada por
el chatbot puede no tener dueño, y una persona puede publicar sin tener tienda —5 de
las 23 publicaciones están así—.

Dos tablas duplicarían cada consulta de contador y cada índice para una distinción
que a quien mira no le importa. `num_nonnulls(seller_id, followed_id) = 1` garantiza
que cada fila apunta a exactamente uno: ni a los dos, ni a ninguno.

LA UNICIDAD VA AQUÍ Y NO EN EL CÓDIGO
───────────────────────────────────────────────────────────────────────────────
Dos índices únicos PARCIALES, uno por destino. Parciales porque la columna del otro
destino es NULL y en Postgres dos NULL no chocan: un índice sobre las tres columnas
dejaría pasar filas repetidas.

Sin ellos, un doble clic o dos pestañas abiertas dejan dos filas y el contador
miente. Con ellos, seguir es un `INSERT ... ON CONFLICT DO NOTHING` y la carrera
deja de existir.

`follower_id` y `followed_id` son `text` porque `users.id` lo es (lo dejó así la
unificación para NextAuth, migración 0020); `seller_id` es `uuid`.

Todo va `ON DELETE CASCADE`: si se borra la cuenta o la tienda, sus seguimientos no
tienen a quién apuntar.

NADIE SE SIGUE A SÍ MISMO
───────────────────────────────────────────────────────────────────────────────
El CHECK lo cubre para la persona. Para la tienda NO se puede expresar en SQL: el
dueño vive en `sellers.user_id`, otra tabla, y un CHECK no puede consultarla. Esa
mitad la decide la interfaz — al dueño no se le ofrece el botón — y queda dicho aquí
para que nadie la busque en la base.

Revision ID: 0031_2026_08_09
Revises: 0030_2026_08_08
Create Date: 2026-08-09

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0031_2026_08_09"
down_revision: str | None = "0030_2026_08_08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "follows"
_ONE_TARGET = "follows_one_target"
_NOT_SELF = "follows_not_self"
_UQ_SELLER = "uq_follows_follower_seller"
_UQ_USER = "uq_follows_follower_user"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "follower_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "seller_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("sellers.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "followed_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("num_nonnulls(seller_id, followed_id) = 1", name=_ONE_TARGET),
        sa.CheckConstraint("followed_id IS NULL OR followed_id <> follower_id", name=_NOT_SELF),
    )

    # Parciales: sobre las tres columnas no servirían, porque dos NULL no chocan en Postgres.
    op.create_index(
        _UQ_SELLER,
        _TABLE,
        ["follower_id", "seller_id"],
        unique=True,
        postgresql_where=sa.text("seller_id IS NOT NULL"),
    )
    op.create_index(
        _UQ_USER,
        _TABLE,
        ["follower_id", "followed_id"],
        unique=True,
        postgresql_where=sa.text("followed_id IS NOT NULL"),
    )

    # El contador de una página es "cuántos siguen a ESTE destino": se lee por el destino, no por
    # quien sigue, así que los únicos de arriba —que empiezan por `follower_id`— no le sirven.
    op.create_index("ix_follows_seller", _TABLE, ["seller_id"])
    op.create_index("ix_follows_followed", _TABLE, ["followed_id"])


def downgrade() -> None:
    op.drop_table(_TABLE)
