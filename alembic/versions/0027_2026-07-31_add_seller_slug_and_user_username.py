"""Give sellers and users a public address of their own

Slice 1 of docs/features/vendedores-y-tiendas.md in the comida-justa repo. A seller profile
already has everything a public page needs (name, phone, logo, description, membership) except
a name that can live in a URL. Same for a user profile.

sellers.slug
- The `<handle>` in `hazlosano.com/tienda/<handle>`. Nullable because the chatbot creates
  sellers without ever touching the website; the web app always writes one. UNIQUE, so two
  stores can never claim the same address — the check in the use case is a nicer error message,
  not the guarantee.

users.username
- The `<username>` in `hazlosano.com/u/<username>`. Unused until slice 4 and shipped here on
  purpose: a migration against the SHARED database is the expensive, risky operation of this
  feature, and two migrations are twice the risk for one nullable column.

Both namespaces are separate (`/tienda/...` vs `/u/...` vs the post slugs at the root), so a
store handle can equal a username or a post slug without either shadowing the other.

The only data written is the address of the seller that already exists ('Hazlo Sano'), so
/tienda/hazlo-sano works the moment the web app ships — no data migration needed.

Revision ID: 0027_2026_07_31
Revises: 0026_2026_07_28
Create Date: 2026-07-31 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027_2026_07_31"
down_revision: str | None = "0026_2026_07_28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── sellers ──────────────────────────────────────────────────────────────
    op.add_column("sellers", sa.Column("slug", sa.Text(), nullable=True))

    # One statement per execute: asyncpg rejects multiple commands in a prepared statement.
    op.execute(
        "UPDATE sellers SET slug = 'hazlo-sano' WHERE name = 'Hazlo Sano' AND slug IS NULL"
    )

    # NULLs don't collide in Postgres, so sellers created by the bot without an address
    # coexist with the unique index.
    op.create_index("ix_sellers_slug", "sellers", ["slug"], unique=True)

    # ── users ────────────────────────────────────────────────────────────────
    op.add_column("users", sa.Column("username", sa.Text(), nullable=True))
    op.create_index("ix_users_username", "users", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "username")

    op.drop_index("ix_sellers_slug", table_name="sellers")
    op.drop_column("sellers", "slug")
