"""Progreso privado y celebraciones publicas de retos atomicos

Slice 1 de docs/features/retos-atomicos.md (repo comida-justa).

Las definiciones de los retos viven versionadas en la aplicacion. Estas tablas guardan solamente
quien empezo, si completo su primera repeticion y si decidio publicar ese hito. La celebracion esta
separada del progreso para que privado sea el default y retirar consentimiento no borre lo logrado.

No se reutiliza `posts`: un logro no pertenece a busqueda, embeddings, RSS, categorias, carrito ni
la paginacion del feed. Las dos tablas son nuevas y esta migracion no modifica datos existentes.

Revision ID: 0033_2026_08_10
Revises: 0032_2026_08_09
Create Date: 2026-08-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0033_2026_08_10"
down_revision: str | None = "0032_2026_08_09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PROGRESS = "habit_challenge_progress"
_CELEBRATIONS = "habit_celebrations"


def upgrade() -> None:
    op.create_table(
        _PROGRESS,
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("challenge_key", sa.Text(), nullable=False),
        sa.Column(
            "started_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("first_cycle_completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("user_id", "challenge_key"),
    )

    op.create_table(
        _CELEBRATIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("challenge_key", sa.Text(), nullable=False),
        sa.Column("milestone", sa.Text(), nullable=False),
        sa.Column(
            "published_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("withdrawn_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id", "challenge_key"],
            [f"{_PROGRESS}.user_id", f"{_PROGRESS}.challenge_key"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "user_id",
            "challenge_key",
            "milestone",
            name="uq_habit_celebrations_milestone",
        ),
        sa.CheckConstraint(
            "milestone IN ('first_cycle')",
            name="habit_celebrations_known_milestone",
        ),
    )

    op.create_index(
        "ix_habit_celebrations_active",
        _CELEBRATIONS,
        [sa.text("published_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text("withdrawn_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table(_CELEBRATIONS)
    op.drop_table(_PROGRESS)
