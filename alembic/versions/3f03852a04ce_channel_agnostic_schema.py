"""channel_agnostic_schema

Revision ID: 3f03852a04ce
Revises: b7d0da108017
Create Date: 2026-02-22 13:53:37.497754

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3f03852a04ce"
down_revision: str | Sequence[str] | None = "b7d0da108017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create the PostgreSQL enum type first — autogenerate omits this for new types
    messagechannel = sa.Enum("WHATSAPP", "INSTAGRAM", "MESSENGER", "TELEGRAM", "UNKNOWN", name="messagechannel")
    messagechannel.create(op.get_bind(), checkfirst=True)

    op.alter_column(
        "ai_training_logs",
        "ai_response_json",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        type_=sa.JSON(),
        existing_nullable=False,
    )
    op.add_column(
        "messages",
        sa.Column(
            "channel",
            sa.Enum("WHATSAPP", "INSTAGRAM", "MESSENGER", "TELEGRAM", "UNKNOWN", name="messagechannel"),
            nullable=False,
            server_default="WHATSAPP",
        ),
    )
    op.add_column("messages", sa.Column("external_message_id", sa.String(), nullable=True))
    op.drop_index(op.f("ix_messages_whatsapp_id"), table_name="messages")
    op.create_index(op.f("ix_messages_external_message_id"), "messages", ["external_message_id"], unique=True)
    op.drop_column("messages", "whatsapp_id")
    op.add_column("users", sa.Column("external_id", sa.String(), nullable=False, server_default="unknown"))
    op.drop_index(op.f("ix_users_phone_number"), table_name="users")
    op.create_index(op.f("ix_users_external_id"), "users", ["external_id"], unique=True)
    op.drop_column("users", "phone_number")
    # Remove server defaults after backfilling (they were only needed for the migration)
    op.alter_column("messages", "channel", server_default=None)
    op.alter_column("users", "external_id", server_default=None)
    # ### end Alembic commands ###


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "users", sa.Column("phone_number", sa.VARCHAR(), autoincrement=False, nullable=False, server_default="unknown")
    )
    op.drop_index(op.f("ix_users_external_id"), table_name="users")
    op.create_index(op.f("ix_users_phone_number"), "users", ["phone_number"], unique=True)
    op.drop_column("users", "external_id")
    op.alter_column("users", "phone_number", server_default=None)
    op.add_column("messages", sa.Column("whatsapp_id", sa.VARCHAR(), autoincrement=False, nullable=True))
    op.drop_index(op.f("ix_messages_external_message_id"), table_name="messages")
    op.create_index(op.f("ix_messages_whatsapp_id"), "messages", ["whatsapp_id"], unique=True)
    op.drop_column("messages", "external_message_id")
    op.drop_column("messages", "channel")
    op.alter_column(
        "ai_training_logs",
        "ai_response_json",
        existing_type=sa.JSON(),
        type_=postgresql.JSONB(astext_type=sa.Text()),
        existing_nullable=False,
    )
    # Drop the PostgreSQL enum type after removing all columns that use it
    sa.Enum(name="messagechannel").drop(op.get_bind(), checkfirst=True)
    # ### end Alembic commands ###
