"""Catalogo de practicas y estudios de los cuatro pilares

Slice 1 de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
No existe el objeto «práctica», y eso rompe las dos aplicaciones que comparten
esta base.

En el sitio, la misma acción está escrita tres veces por idioma. Salir a recibir
luz al despertar vive en `ritualStep1`, en `morningDescription` y en
`catalogLightItem1`. Ya se desincronizaron: el catálogo de Sueño pide respirar
«alargando la salida del aire» y la nota de Mente dice explícitamente que eso NO
es lo que sostiene la evidencia —el ensayo de 2024 y su réplica no hallaron
diferencia de HRV entre 1:1 y 1:2—. Es la misma práctica contradiciéndose a sí
misma en dos páginas, porque está escrita dos veces.

En el bot es peor. Sus `product_related_intents` SON los cuatro pilares, y 69 de
sus 92 sesiones de `product_recommendations` pidieron uno. En las 69 lo único que
supo hacer fue buscar productos que vender. Su instrucción de sistema le ordena
apoyarse en conocimiento científico y no tiene ni un estudio a mano: los 116 DOIs
curados viven en un array de TypeScript del otro repositorio.

SEIS TABLAS NUEVAS, NINGUNA EXISTENTE TOCADA
───────────────────────────────────────────────────────────────────────────────
Esta migración no altera ni una columna de lo que ya hay. No toca
`habit_challenge_progress` ni sus 9 inscripciones reales, ni las 18 repeticiones,
ni las 8 celebraciones. Los cuatro retos atómicos siguen funcionando igual.

El puente con ellos es `practices.challenge_key`: los cuatro retos tienen su fila
en `practices`, y unificar el seguimiento es otra entrega, con backfill y
aprobación aparte.

POR QUE `pillars` EXISTIENDO `categories`
───────────────────────────────────────────────────────────────────────────────
Porque `categories` tiene SEIS raíces, no cuatro: además de los pilares están
`cuidado_personal` y `hogar_y_limpieza`. Una FK directa a `categories.key`
dejaría que una práctica se declarara pilar «hogar y limpieza».

Son cuatro filas que le dan a la FK algo verdadero que decir, y que enlazan con
la taxonomía en vez de duplicarla: `pillars.category_key` es único y apunta a la
raíz, así que la sección «cerca de ti» de cada pilar sigue saliendo de un JOIN.

`pillars.bot_intent`: LA EQUIVALENCIA QUE HOY VIVE EN TRES SITIOS
───────────────────────────────────────────────────────────────────────────────
Que «Sleep and rest» es el pilar del descanso está escrito hoy en una lista de
literales de Python (`orchestrator.py`), en una enumeración dentro de un prompt de
5194 caracteres (tabla `prompts`) y en `habitChallengeExperiences.ts` del sitio.
Ninguno de los tres sabe de los otros.

Aquí se afirma una vez. El bot resuelve la intención con un JOIN en vez de con un
`if`, y el día que se renombre una intención se renombra en una fila.

`practice_translations.embedding`: LA MISMA DECISION QUE `post_translations`
───────────────────────────────────────────────────────────────────────────────
El vector se deriva del TEXTO y el texto cambia con el idioma, así que vive por
traducción y no por práctica — exactamente el reparto que ya hizo la 0023.

768 dimensiones = `gemini-embedding-001`, el mismo modelo del catálogo. Con otro
modelo la consulta no falla: devuelve vecinos absurdos, que es peor que fallar.

Nace nula. Se llena cuando el bot empiece a recomendar prácticas; que la columna
exista desde aquí ahorra una segunda migración sobre una tabla que para entonces
ya tendrá contenido curado.

`practice_translations.safety_note`: LA ADVERTENCIA VIAJA CON LA PRACTICA
───────────────────────────────────────────────────────────────────────────────
En el sitio, la advertencia de cada ritual vive suelta y el artículo entero le da
contexto. En un chat no hay artículo: la práctica llega sola.

El prompt del bot ya carga con «Avoid Strong Medical Claims» y «Do Not Provide
Medical Diagnosis», y esas reglas sólo se pueden cumplir si la advertencia va
pegada al consejo. Es el modo real en que este producto puede hacer daño, y por
eso la columna es del contenido y no de la presentación.

DOS TABLAS N:N, Y POR QUE NO SON COLUMNAS
───────────────────────────────────────────────────────────────────────────────
`practice_pillars` es N:N porque respirar despacio es Sueño Y es Mente. Con una
columna `pillar_key` habría que escribir la práctica dos veces, que es justo el
defecto que esta migración viene a arreglar. El índice parcial único deja una
sola primaria por práctica: la que decide de qué pilar es la portada.

`practice_studies` es N:N porque un estudio sostiene varias prácticas y una
práctica se apoya en varios estudios. No lleva un campo `claim`: la afirmación que
el estudio sostiene ES el `summary` de la práctica, y un `claim` por par sería
texto traducible, o sea una séptima tabla, para decir otra vez lo mismo.

`ON DELETE RESTRICT` hacia `studies` y no CASCADE: retirar una práctica no puede
llevarse por delante un estudio que otras citan.

QUE ES NULO Y QUE SIGNIFICA
───────────────────────────────────────────────────────────────────────────────
    practices.challenge_key    NULL → no es uno de los cuatro retos atómicos
    practices.author_user_id   NULL → curada por la casa, no propuesta por alguien
    practices.effort_minutes   NULL → no se mide en minutos (un cuarto oscuro no
                                      dura nada, se es o no se es)
    studies.title/journal/year NULL → Crossref no conocía ese DOI. Se pierde el
                                      título, no el enlace: queda como está hoy.
    studies.design             NULL → no consta. Sembrarlo a ojo sería inventar
                                      autoridad, que es peor que no tenerla.

`author_user_id` nace aquí aunque hoy nadie proponga prácticas porque es la
columna que convierte esto en red social sin una segunda migración. Y como
`public.users` ya es una sola tabla para los dos canales —15 usuarios de la web
con email, 6 del bot con su id de Telegram—, el día que alguien proponga una
práctica desde el chat no hace falta nada más.

Revision ID: 0049_2026_09_04
Revises: 0048_2026_09_03
Create Date: 2026-09-04

"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0049_2026_09_04"
down_revision: str | None = "0048_2026_09_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PILLARS = "pillars"
_STUDIES = "studies"
_PRACTICES = "practices"
_TRANSLATIONS = "practice_translations"
_PRACTICE_PILLARS = "practice_pillars"
_PRACTICE_STUDIES = "practice_studies"

_EMBEDDING_DIMENSIONS = 768

_KNOWN_DESIGNS = (
    "rct",
    "meta_analysis",
    "systematic_review",
    "cohort",
    "cross_sectional",
    "mechanism",
    "guideline",
)
_KNOWN_STATUSES = ("draft", "published", "retired")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        _PILLARS,
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column(
            "category_key",
            sa.Text(),
            sa.ForeignKey("categories.key", onupdate="CASCADE", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        # Nula mientras una intención del bot no exista todavía para ese pilar.
        sa.Column("bot_intent", sa.Text(), nullable=True, unique=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    op.create_table(
        _STUDIES,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Sin el prefijo `https://doi.org/`: el DOI es el identificador y la URL es
        # una forma de resolverlo. Guardar la URL obligaría a recortarla en cada
        # consulta y dejaría dos filas para el mismo estudio el día que cambie el
        # resolutor.
        sa.Column("doi", sa.Text(), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("journal", sa.Text(), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("design", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            f"design IS NULL OR design IN ({_quoted(_KNOWN_DESIGNS)})",
            name="studies_known_design",
        ),
        # El año de un estudio no puede ser anterior a la primera revista con
        # revisión por pares. El límite alto es abierto a propósito: hay artículos
        # publicados con fecha del año siguiente.
        sa.CheckConstraint(
            "year IS NULL OR year BETWEEN 1665 AND 2100",
            name="studies_plausible_year",
        ),
    )

    op.create_table(
        _PRACTICES,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column("challenge_key", sa.Text(), nullable=True, unique=True),
        sa.Column("effort_minutes", sa.SmallInteger(), nullable=True),
        sa.Column("cost_level", sa.SmallInteger(), nullable=True),
        sa.Column(
            "author_user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("published_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            f"status IN ({_quoted(_KNOWN_STATUSES)})",
            name="practices_known_status",
        ),
        # Publicada es publicada: sin fecha, la lista pública no puede ordenar ni
        # decir desde cuándo existe el consejo que está dando.
        sa.CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="practices_published_has_date",
        ),
        sa.CheckConstraint(
            "effort_minutes IS NULL OR effort_minutes > 0",
            name="practices_effort_is_positive",
        ),
        # 0 gratis · 1 poco · 2 compra. Tres niveles y no un precio: el costo de una
        # práctica depende de dónde se compre, y prometer una cifra sería mentir.
        sa.CheckConstraint(
            "cost_level IS NULL OR cost_level BETWEEN 0 AND 2",
            name="practices_known_cost_level",
        ),
    )
    op.create_index(
        "ix_practices_published",
        _PRACTICES,
        [sa.text("published_at DESC")],
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_index("ix_practices_author", _PRACTICES, ["author_user_id"])

    op.create_table(
        _TRANSLATIONS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "practice_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_PRACTICES}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("how_to", sa.Text(), nullable=True),
        sa.Column("safety_note", sa.Text(), nullable=True),
        sa.Column(
            "embedding",
            pgvector.sqlalchemy.vector.VECTOR(dim=_EMBEDDING_DIMENSIONS),
            nullable=True,
        ),
        sa.UniqueConstraint("practice_id", "locale", name="uq_practice_translations_locale"),
    )
    # Mismo índice y mismo operador que `post_translations`: la consulta usa `<=>`,
    # así que el HNSW tiene que ser `vector_cosine_ops` o no se usa.
    op.execute(
        f"CREATE INDEX ix_practice_translations_embedding ON {_TRANSLATIONS} "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        _PRACTICE_PILLARS,
        sa.Column(
            "practice_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_PRACTICES}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "pillar_key",
            sa.Text(),
            sa.ForeignKey(f"{_PILLARS}.key", onupdate="CASCADE", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.PrimaryKeyConstraint("practice_id", "pillar_key"),
    )
    # Una práctica puede servir a varios pilares, pero sólo uno la lleva en su
    # portada. Sin esto, «respirar despacio» aparecería como titular de dos.
    op.create_index(
        "uq_practice_pillars_one_primary",
        _PRACTICE_PILLARS,
        ["practice_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )
    op.create_index("ix_practice_pillars_pillar", _PRACTICE_PILLARS, ["pillar_key"])

    op.create_table(
        _PRACTICE_STUDIES,
        sa.Column(
            "practice_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_PRACTICES}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "study_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey(f"{_STUDIES}.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("practice_id", "study_id"),
    )
    op.create_index("ix_practice_studies_study", _PRACTICE_STUDIES, ["study_id"])


def downgrade() -> None:
    op.drop_table(_PRACTICE_STUDIES)
    op.drop_table(_PRACTICE_PILLARS)
    op.drop_table(_TRANSLATIONS)
    op.drop_table(_PRACTICES)
    op.drop_table(_STUDIES)
    op.drop_table(_PILLARS)
