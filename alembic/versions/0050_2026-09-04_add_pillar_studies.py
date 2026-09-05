"""Bibliografia del pilar, aparte de las citas de cada practica

Slice 1 de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

LO QUE LA SEMILLA DEJO AL DESCUBIERTO
───────────────────────────────────────────────────────────────────────────────
De los 43 estudios del pilar del descanso, sólo 13 sostienen una práctica
concreta. Los otros 30 no son citas de nada: son la bibliografía del pilar. «Sleep
is essential to health: an American Academy of Sleep Medicine position statement»
no dice que apagues el teléfono, dice por qué el pilar existe.

`practice_studies` no los alcanza, y forzarlos ahí habría significado inventar que
un artículo de posición sostiene una práctica que no menciona — exactamente la
autoridad fabricada que este catálogo existe para evitar.

SON DOS RELACIONES, Y LAS DOS SON REALES
───────────────────────────────────────────────────────────────────────────────
    practice_studies   este estudio sostiene ESTA acción
    pillar_studies     este estudio es parte del cuerpo de evidencia del pilar

La segunda no es nueva: es literalmente lo que hoy codifican los cuatro arrays de
`references.ts` (43 + 25 + 24 + 24). Esta tabla es ese archivo, hecho dato, y por
eso es lo que permite borrarlo cuando los cuatro pilares estén sembrados.

N:N Y NO UNA COLUMNA EN `studies`
───────────────────────────────────────────────────────────────────────────────
Una columna `pillar_key` habría sido más barata y ya está desmentida por los datos
sembrados: 10.1073/pnas.2301608120 —la luz exterior y el adelanto del sueño— vive
en la bibliografía de Movimiento y sostiene dos prácticas de Sueño. El puente
entre dos pilares es el caso interesante, no la excepción a tolerar.

`ON DELETE RESTRICT` hacia `studies`, igual que en `practice_studies`: retirar un
pilar no puede llevarse por delante estudios que otro cita.

Revision ID: 0050_2026_09_04
Revises: 0049_2026_09_04
Create Date: 2026-09-04

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0050_2026_09_04"
down_revision: str | None = "0049_2026_09_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PILLAR_STUDIES = "pillar_studies"


def upgrade() -> None:
    op.create_table(
        _PILLAR_STUDIES,
        sa.Column(
            "pillar_key",
            sa.Text(),
            sa.ForeignKey("pillars.key", onupdate="CASCADE", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "study_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("studies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        # El orden en que la bibliografía se presenta. No es alfabético ni por año:
        # es el orden en que se fue construyendo la lista, que agrupa por tema.
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("pillar_key", "study_id"),
    )
    op.create_index("ix_pillar_studies_study", _PILLAR_STUDIES, ["study_id"])


def downgrade() -> None:
    op.drop_table(_PILLAR_STUDIES)
