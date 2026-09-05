"""Los temas del catalogo de cada pilar

Slice 2b de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

LO QUE FALTABA PARA QUE `PillarCatalog` SEA DATO
───────────────────────────────────────────────────────────────────────────────
Cada pilar agrupa parte de sus prácticas en tres o cuatro temas —«Anclaje de luz
solar», «Proximidad y pausas activas»— y cada tema dice dos cosas que la práctica
suelta no dice: qué le hace al cuerpo y qué le hace al entorno. Eso vivía en
sesenta claves de i18n por idioma y no lo podía leer nadie más.

UN SOLO MODELO, DOS GRANULARIDADES
───────────────────────────────────────────────────────────────────────────────
Al preparar esta migración pareció que hacían falta dos modelos: en Movimiento y
Mente los ítems del catálogo son acciones, y en Alimentación parecían
ingredientes («Leguminosas locales: frijol negro, bayo o pinto»).

No lo son. Son la misma cosa escrita a otra granularidad:

    Movimiento, «Proximidad y pausas activas»
      4 ítems  →  3 acciones distintas, ya sembradas por separado

    Alimentacion, «Proteinas de calidad»
      4 items  →  4 opciones de UNA accion, ya sembradas dentro de su `how_to`

Por eso basta una tabla de temas para los cuatro. Los de Alimentación agrupan una
o dos prácticas y los de Movimiento tres; eso es cómo se escribió el contenido, no
una distorsión del modelo. Lo que NO se hizo fue partir «comer frijol» y «comer
huevo de granja» en dos prácticas: no son dos hábitos, son dos maneras de hacer
uno, y partirlos inflaría el catálogo con casi-duplicados.

`practices.theme_id` ES NULABLE, Y ESO SIGNIFICA ALGO
───────────────────────────────────────────────────────────────────────────────
Un tema agrupa **parte** de las prácticas de su pilar, no todas. Los cuatro
rituales no están en ningún tema —son la práctica insignia del pilar, no una fila
de su catálogo— y en Alimentación el catálogo trata de ingredientes, así que las
prácticas sobre *cómo* se come (la triada, cenar al atardecer, cenar en presencia)
tampoco tienen tema.

Nulo no es «falta clasificar»: es «esta práctica no vive en el catálogo».

POR QUE EL TEMA NO GUARDA SU PILAR EN LA PRACTICA
───────────────────────────────────────────────────────────────────────────────
El tema conoce su pilar (`pillar_key`) y la práctica conoce su tema. Que el tema
de una práctica pertenezca al pilar del que esa práctica es portada es una
invariante que la base no puede afirmar con una FK —haría falta comparar contra
`practice_pillars`— y que sí comprueba la semilla, fila por fila.

Revision ID: 0054_2026_09_05
Revises: 0053_2026_09_05
Create Date: 2026-09-05

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0054_2026_09_05"
down_revision: str | None = "0053_2026_09_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_THEMES = "pillar_themes"
_THEME_TRANSLATIONS = "pillar_theme_translations"
_PRACTICES = "practices"


def upgrade() -> None:
    op.create_table(
        _THEMES,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "pillar_key",
            sa.Text(),
            sa.ForeignKey("pillars.key", onupdate="CASCADE", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.create_index("ix_pillar_themes_pillar", _THEMES, ["pillar_key", "sort_order"])

    op.create_table(
        _THEME_TRANSLATIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "theme_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_THEMES}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        # Los dos impactos van juntos y en la misma fila, no en una seccion de
        # sostenibilidad aparte: son la misma decision, y separarlos volveria
        # opcional la mitad que sostiene al barrio.
        sa.Column("body_impact", sa.Text(), nullable=False),
        sa.Column("local_impact", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "theme_id", "locale", name="uq_pillar_theme_translations_locale"
        ),
    )

    op.add_column(
        _PRACTICES,
        sa.Column(
            "theme_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_THEMES}.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_practices_theme", _PRACTICES, ["theme_id"])


def downgrade() -> None:
    op.drop_index("ix_practices_theme", table_name=_PRACTICES)
    op.drop_column(_PRACTICES, "theme_id")
    op.drop_table(_THEME_TRANSLATIONS)
    op.drop_table(_THEMES)
