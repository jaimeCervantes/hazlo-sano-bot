"""Unify users table for NextAuth compat: change PK to text, add auth columns, create auth tables

Revision ID: a1b2c3d4e5f6
Revises: b2e05c09c374
Create Date: 2026-07-15 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "b2e05c09c374"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("messages_user_id_fkey", "messages", type_="foreignkey")
    op.drop_constraint("orders_user_id_fkey", "orders", type_="foreignkey")
    op.drop_constraint("ai_training_logs_user_id_fkey", "ai_training_logs", type_="foreignkey")
    op.drop_constraint(
        "product_recommendations_user_id_fkey", "product_recommendations", type_="foreignkey"
    )

    op.execute("ALTER TABLE users ALTER COLUMN id TYPE text USING id::text")
    op.execute("ALTER TABLE messages ALTER COLUMN user_id TYPE text USING user_id::text")
    op.execute("ALTER TABLE orders ALTER COLUMN user_id TYPE text USING user_id::text")
    op.execute("ALTER TABLE ai_training_logs ALTER COLUMN user_id TYPE text USING user_id::text")
    op.execute(
        "ALTER TABLE product_recommendations ALTER COLUMN user_id TYPE text USING user_id::text"
    )

    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT gen_random_uuid()::text")

    op.add_column("users", sa.Column("email", sa.Text(), nullable=True))
    op.add_column(
        "users", sa.Column("email_verified", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("users", sa.Column("image", sa.Text(), nullable=True))
    op.create_unique_constraint("users_email_unique", "users", ["email"])

    op.create_foreign_key(
        "messages_user_id_fkey", "messages", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "orders_user_id_fkey", "orders", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "ai_training_logs_user_id_fkey", "ai_training_logs", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "product_recommendations_user_id_fkey",
        "product_recommendations",
        "users",
        ["user_id"],
        ["id"],
    )

    op.create_table(
        "accounts",
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_account_id", sa.Text(), nullable=False),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column("access_token", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.Integer(), nullable=True),
        sa.Column("token_type", sa.Text(), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("id_token", sa.Text(), nullable=True),
        sa.Column("session_state", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("provider", "provider_account_id"),
    )

    op.create_table(
        "sessions",
        sa.Column("session_token", sa.Text(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Text(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "verification_tokens",
        sa.Column("identifier", sa.Text(), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("identifier", "token"),
    )


def downgrade() -> None:
    op.drop_table("verification_tokens")
    op.drop_table("sessions")
    op.drop_table("accounts")

    op.drop_constraint("users_email_unique", "users", type_="unique")
    op.drop_column("users", "image")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "email")

    op.drop_constraint("messages_user_id_fkey", "messages", type_="foreignkey")
    op.drop_constraint("orders_user_id_fkey", "orders", type_="foreignkey")
    op.drop_constraint("ai_training_logs_user_id_fkey", "ai_training_logs", type_="foreignkey")
    op.drop_constraint(
        "product_recommendations_user_id_fkey", "product_recommendations", type_="foreignkey"
    )

    op.execute("ALTER TABLE users ALTER COLUMN id TYPE uuid USING id::uuid")
    op.execute("ALTER TABLE messages ALTER COLUMN user_id TYPE uuid USING user_id::uuid")
    op.execute("ALTER TABLE orders ALTER COLUMN user_id TYPE uuid USING user_id::uuid")
    op.execute("ALTER TABLE ai_training_logs ALTER COLUMN user_id TYPE uuid USING user_id::uuid")
    op.execute(
        "ALTER TABLE product_recommendations ALTER COLUMN user_id TYPE uuid USING user_id::uuid"
    )

    op.execute("ALTER TABLE users ALTER COLUMN id SET DEFAULT gen_random_uuid()")

    op.create_foreign_key(
        "messages_user_id_fkey", "messages", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "orders_user_id_fkey", "orders", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "ai_training_logs_user_id_fkey", "ai_training_logs", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "product_recommendations_user_id_fkey",
        "product_recommendations",
        "users",
        ["user_id"],
        ["id"],
    )
