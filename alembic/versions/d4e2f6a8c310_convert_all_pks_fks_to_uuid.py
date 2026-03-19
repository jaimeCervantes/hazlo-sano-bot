"""Convert all PKs and FKs to UUID

Revision ID: d4e2f6a8c310
Revises: c9a1e3f5b271
Create Date: 2026-03-15 15:07:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e2f6a8c310"
down_revision: str | Sequence[str] | None = "c9a1e3f5b271"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Convert all integer/varchar primary keys and their foreign keys to UUID.

    Strategy: use raw SQL for the tricky SERIAL→UUID conversions since
    `op.alter_column` can't drop an existing serial default and change
    type atomically.
    """

    # ── 1. Drop all FK constraints ────────────────────────────────────────
    op.drop_constraint("fk_products_seller_id", "products", type_="foreignkey")
    op.drop_constraint("branches_seller_id_fkey", "branches", type_="foreignkey")
    op.drop_constraint("messages_user_id_fkey", "messages", type_="foreignkey")
    op.drop_constraint("orders_user_id_fkey", "orders", type_="foreignkey")
    op.drop_constraint("ai_training_logs_user_id_fkey", "ai_training_logs", type_="foreignkey")

    # ── 2. Clear all data (type conversion is destructive for dev) ────────
    op.execute("DELETE FROM ai_training_logs")
    op.execute("DELETE FROM messages")
    op.execute("DELETE FROM orders")
    op.execute("DELETE FROM branches")
    op.execute("DELETE FROM products")
    op.execute("DELETE FROM sellers")
    op.execute("DELETE FROM users")

    # ── 3. Drop FK columns from child tables ──────────────────────────────
    op.drop_index("ix_products_seller_id", table_name="products")
    op.drop_column("products", "seller_id")
    op.drop_column("branches", "seller_id")
    op.drop_column("messages", "user_id")
    op.drop_column("orders", "user_id")
    op.drop_column("ai_training_logs", "user_id")

    # ── 4. Convert sellers PK (VARCHAR → UUID) ────────────────────────────
    op.execute("ALTER TABLE sellers ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE sellers ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE sellers ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 5. Convert products PK (VARCHAR → UUID) ──────────────────────────
    op.execute("ALTER TABLE products ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE products ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE products ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 6. Convert branches PK (INTEGER/SERIAL → UUID) ───────────────────
    op.execute("ALTER TABLE branches ALTER COLUMN id DROP DEFAULT")
    # Drop the sequence created by SERIAL
    op.execute("DROP SEQUENCE IF EXISTS branches_id_seq")
    op.execute("ALTER TABLE branches ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE branches ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 7. Convert users PK (INTEGER/SERIAL → UUID) ──────────────────────
    op.execute("ALTER TABLE users ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE IF EXISTS users_id_seq")
    op.execute("ALTER TABLE users ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 8. Convert messages PK (INTEGER/SERIAL → UUID) ───────────────────
    op.execute("ALTER TABLE messages ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE IF EXISTS messages_id_seq")
    op.execute("ALTER TABLE messages ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE messages ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 9. Convert orders PK (INTEGER/SERIAL → UUID) ─────────────────────
    op.execute("ALTER TABLE orders ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE IF EXISTS orders_id_seq")
    op.execute("ALTER TABLE orders ALTER COLUMN id TYPE UUID USING gen_random_uuid()")
    op.execute("ALTER TABLE orders ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 10. ai_training_logs PK already UUID, just ensure server_default ──
    op.execute("ALTER TABLE ai_training_logs ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    # ── 11. Re-add FK columns as UUID ─────────────────────────────────────
    op.add_column("products", sa.Column("seller_id", UUID(as_uuid=True), nullable=True))
    op.create_index("ix_products_seller_id", "products", ["seller_id"], unique=False)
    op.create_foreign_key("fk_products_seller_id", "products", "sellers", ["seller_id"], ["id"])

    op.add_column(
        "branches",
        sa.Column("seller_id", UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
    )
    op.create_index("ix_branches_seller_id", "branches", ["seller_id"], unique=False)
    op.create_foreign_key("branches_seller_id_fkey", "branches", "sellers", ["seller_id"], ["id"])
    op.alter_column("branches", "seller_id", server_default=None)

    op.add_column(
        "messages",
        sa.Column("user_id", UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
    )
    op.create_foreign_key("messages_user_id_fkey", "messages", "users", ["user_id"], ["id"])
    op.alter_column("messages", "user_id", server_default=None)

    op.add_column(
        "orders", sa.Column("user_id", UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()"))
    )
    op.create_foreign_key("orders_user_id_fkey", "orders", "users", ["user_id"], ["id"])
    op.alter_column("orders", "user_id", server_default=None)

    op.add_column("ai_training_logs", sa.Column("user_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("ai_training_logs_user_id_fkey", "ai_training_logs", "users", ["user_id"], ["id"])


def downgrade() -> None:
    """Revert UUID columns back to original types.

    WARNING: This is a destructive downgrade — all data will be lost.
    """
    # Drop FK constraints
    op.drop_constraint("ai_training_logs_user_id_fkey", "ai_training_logs", type_="foreignkey")
    op.drop_constraint("orders_user_id_fkey", "orders", type_="foreignkey")
    op.drop_constraint("messages_user_id_fkey", "messages", type_="foreignkey")
    op.drop_constraint("fk_products_seller_id", "products", type_="foreignkey")
    op.drop_constraint("branches_seller_id_fkey", "branches", type_="foreignkey")

    # Clear all data
    op.execute("DELETE FROM ai_training_logs")
    op.execute("DELETE FROM messages")
    op.execute("DELETE FROM orders")
    op.execute("DELETE FROM branches")
    op.execute("DELETE FROM products")
    op.execute("DELETE FROM sellers")
    op.execute("DELETE FROM users")

    # Drop UUID FK columns
    op.drop_column("ai_training_logs", "user_id")
    op.drop_column("orders", "user_id")
    op.drop_column("messages", "user_id")
    op.drop_index("ix_branches_seller_id", table_name="branches")
    op.drop_column("branches", "seller_id")
    op.drop_index("ix_products_seller_id", table_name="products")
    op.drop_column("products", "seller_id")

    # Revert PKs back to original types
    op.execute("ALTER TABLE orders ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE orders ALTER COLUMN id TYPE INTEGER USING 0")
    op.execute("CREATE SEQUENCE orders_id_seq OWNED BY orders.id")
    op.execute("ALTER TABLE orders ALTER COLUMN id SET DEFAULT nextval('orders_id_seq')")

    op.execute("ALTER TABLE messages ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE messages ALTER COLUMN id TYPE INTEGER USING 0")
    op.execute("CREATE SEQUENCE messages_id_seq OWNED BY messages.id")
    op.execute("ALTER TABLE messages ALTER COLUMN id SET DEFAULT nextval('messages_id_seq')")

    op.execute("ALTER TABLE users ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE users ALTER COLUMN id TYPE INTEGER USING 0")
    op.execute("CREATE SEQUENCE users_id_seq OWNED BY users.id")
    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq')")

    op.execute("ALTER TABLE branches ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE branches ALTER COLUMN id TYPE INTEGER USING 0")
    op.execute("CREATE SEQUENCE branches_id_seq OWNED BY branches.id")
    op.execute("ALTER TABLE branches ALTER COLUMN id SET DEFAULT nextval('branches_id_seq')")

    op.execute("ALTER TABLE products ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE products ALTER COLUMN id TYPE VARCHAR")

    op.execute("ALTER TABLE sellers ALTER COLUMN id DROP DEFAULT")
    op.execute("ALTER TABLE sellers ALTER COLUMN id TYPE VARCHAR")

    # Re-add FK columns with original types
    op.add_column("products", sa.Column("seller_id", sa.String(), nullable=True))
    op.create_index("ix_products_seller_id", "products", ["seller_id"])
    op.create_foreign_key("fk_products_seller_id", "products", "sellers", ["seller_id"], ["id"])

    op.add_column("branches", sa.Column("seller_id", sa.String(), nullable=False, server_default=""))
    op.create_index("ix_branches_seller_id", "branches", ["seller_id"])
    op.create_foreign_key("branches_seller_id_fkey", "branches", "sellers", ["seller_id"], ["id"])

    op.add_column("messages", sa.Column("user_id", sa.Integer(), nullable=False, server_default="0"))
    op.create_foreign_key("messages_user_id_fkey", "messages", "users", ["user_id"], ["id"])

    op.add_column("orders", sa.Column("user_id", sa.Integer(), nullable=False, server_default="0"))
    op.create_foreign_key("orders_user_id_fkey", "orders", "users", ["user_id"], ["id"])

    op.add_column("ai_training_logs", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_foreign_key("ai_training_logs_user_id_fkey", "ai_training_logs", "users", ["user_id"], ["id"])

    # Remove ai_training_logs server default
    op.execute("ALTER TABLE ai_training_logs ALTER COLUMN id DROP DEFAULT")
