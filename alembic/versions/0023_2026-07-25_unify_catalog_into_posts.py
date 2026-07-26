"""Unify the chatbot catalog into comida-justa posts (additive step)

Slice 1 of docs/features/catalogo-unificado.md in the comida-justa repo. Prepares `posts`
to hold everything `products` holds, so a publication can be recommended by the chatbot
without a second table to keep in sync. Purely additive: nothing is dropped or migrated
here, and `products` is untouched.

posts
- category / sub_category: allowlist keys validated by the app (NOT free labels), so the
  UI can translate them; NULL = unset.
- is_available: what the chatbot filters on; defaults to TRUE so existing posts stay visible.
- seller_id: who sells it (FK to sellers); NULL until the sellers slice.
- external_url: preserves the legacy `products.product_url` (wa.me catalog links).

post_translations
- tags / embedding: both derive from the TEXT, and the text changes per locale, so they
  belong to the translation, not to the post. Vector dim 768 matches
  gemini-embedding-001 as used by products.embedding.

sellers
- user_id: links a seller profile to a website account. Nullable on purpose — a local
  supplier can exist without ever signing in.

Revision ID: 0023_2026_07_25
Revises: 0022_2026_07_23
Create Date: 2026-07-25 00:00:00.000000

"""

from collections.abc import Sequence

import pgvector
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023_2026_07_25"
down_revision: str | None = "0022_2026_07_23"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # ── posts ────────────────────────────────────────────────────────────────
    op.add_column("posts", sa.Column("category", sa.Text(), nullable=True))
    op.add_column("posts", sa.Column("sub_category", sa.Text(), nullable=True))
    op.add_column(
        "posts",
        sa.Column(
            "is_available",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.add_column(
        "posts",
        sa.Column("seller_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column("posts", sa.Column("external_url", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_posts_seller_id", "posts", "sellers", ["seller_id"], ["id"]
    )
    op.create_index("ix_posts_category", "posts", ["category"], unique=False)
    op.create_index("ix_posts_seller_id", "posts", ["seller_id"], unique=False)

    # ── post_translations ────────────────────────────────────────────────────
    op.add_column(
        "post_translations",
        sa.Column("tags", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False),
    )
    op.add_column(
        "post_translations",
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=768), nullable=True),
    )

    # ── sellers ──────────────────────────────────────────────────────────────
    op.add_column("sellers", sa.Column("user_id", sa.Text(), nullable=True))
    op.create_foreign_key("fk_sellers_user_id", "sellers", "users", ["user_id"], ["id"])
    op.create_index("ix_sellers_user_id", "sellers", ["user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_sellers_user_id", table_name="sellers")
    op.drop_constraint("fk_sellers_user_id", "sellers", type_="foreignkey")
    op.drop_column("sellers", "user_id")

    op.drop_column("post_translations", "embedding")
    op.drop_column("post_translations", "tags")

    op.drop_index("ix_posts_seller_id", table_name="posts")
    op.drop_index("ix_posts_category", table_name="posts")
    op.drop_constraint("fk_posts_seller_id", "posts", type_="foreignkey")
    op.drop_column("posts", "external_url")
    op.drop_column("posts", "seller_id")
    op.drop_column("posts", "is_available")
    op.drop_column("posts", "sub_category")
    op.drop_column("posts", "category")
