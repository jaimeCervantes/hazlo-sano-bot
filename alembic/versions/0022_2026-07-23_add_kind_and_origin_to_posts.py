"""Add kind and origin to comida-justa posts

Distinguishes a listing's type (kind) and provenance (origin) so Hazlo Sano
products (own or resale) can be told apart from community listings.

- kind:   "anuncio" (default) | "producto"
- origin: free text validated by the app against an allowlist
          (hazlo_sano_propio, hazlo_sano_reventa, productor_local,
           reventa_local, productor_foraneo, reventa_foranea); NULL = unset.

Revision ID: 0022_2026_07_23
Revises: f1e2d3c4b5a6
Create Date: 2026-07-23 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022_2026_07_23"
down_revision: str | None = "f1e2d3c4b5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "posts",
        sa.Column(
            "kind",
            sa.Text(),
            server_default=sa.text("'anuncio'"),
            nullable=False,
        ),
    )
    op.add_column("posts", sa.Column("origin", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("posts", "origin")
    op.drop_column("posts", "kind")
