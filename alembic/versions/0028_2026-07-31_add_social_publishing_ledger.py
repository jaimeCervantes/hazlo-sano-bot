"""Ledger de publicación en redes sociales

Soporta el comando `publish`, que manda un mismo contenido a varias redes de una vez.
Publicar en 8 redes es 8 llamadas independientes que fallan por separado: sin registro,
un reintento tras un fallo parcial republica en las que sí habían funcionado.

Dos tablas:

- `social_posts`: la publicación lógica, identificada por el id del frontmatter.
- `social_post_deliveries`: una fila por (publicación, red), con su estado propio.

Decisiones que no son obvias:

- **`id` de texto como PK, no un uuid.** Es el id que el autor escribe en el archivo
  (`2026-08-01-sueno-profundo`). La idempotencia tiene que poder decidirse leyendo el
  archivo, antes de tocar la base; un uuid generado aquí obligaría a un mapeo aparte.
- **`remote_ref` se escribe con estado `pending`, no al confirmar.** Instagram, Threads,
  TikTok y YouTube procesan la subida de forma asíncrona: primero se transfiere el archivo
  y después se consulta el estado. Si el proceso muere durante esa consulta y no guardamos
  la referencia, el reintento vuelve a subir el video entero. Con 200 MB eso es el
  desperdicio más caro del sistema, y es la razón de que esta columna exista.
- **UNIQUE (post_id, network), no PK compuesta.** Deja `record_delivery` como un upsert
  limpio y permite que cada intento conserve su propia fila estable al reintentar.
- **`status` y `network` como texto, no ENUM de Postgres.** Añadir una red es frecuente
  (Bluesky, LinkedIn y X ya están previstos) y un ENUM obligaría a una migración por cada
  una. El dominio ya valida los valores.
- **ON DELETE CASCADE**: borrar la publicación borra su historial; no tiene sentido
  conservar entregas huérfanas.

Revision ID: 0028_2026_07_31
Revises: 0027_2026_07_31
Create Date: 2026-07-31

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0028_2026_07_31"
down_revision: str | None = "0027_2026_07_31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "social_posts",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("body_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "social_post_deliveries",
        sa.Column("id", sa.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("post_id", sa.String(length=128), nullable=False),
        sa.Column("network", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("remote_ref", sa.String(length=255), nullable=True),
        sa.Column("remote_url", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["social_posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("post_id", "network", name="uq_social_post_deliveries_post_network"),
    )
    op.create_index("ix_social_post_deliveries_post_id", "social_post_deliveries", ["post_id"])


def downgrade() -> None:
    op.drop_index("ix_social_post_deliveries_post_id", table_name="social_post_deliveries")
    op.drop_table("social_post_deliveries")
    op.drop_table("social_posts")
