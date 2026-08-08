"""Lo que la búsqueda y el i18n del sitio llevaban esperando de la base

Cierra de una vez las cuatro cosas que `docs/features/pendientes.md` (repo comida-justa)
tenía bloqueadas en Alembic. Van juntas a propósito: una migración contra la base
COMPARTIDA es la operación cara y arriesgada, y cuatro migraciones son cuatro veces el
riesgo por cambios que ninguno depende del otro.

────────────────────────────────────────────────────────────────────────────────
1. UNICIDAD QUE SE DABA POR HECHA Y NO EXISTÍA
────────────────────────────────────────────────────────────────────────────────

`docs/features/i18n.md:89` afirmaba `UNIQUE(post_id, locale)` desde el primer día y
NINGUNA migración lo creaba. Tampoco había unicidad sobre `slug`. Lo sostenía el código:
el INSERT de traducciones lleva su `WHERE NOT EXISTS` en la misma sentencia y
`createUniqueSlug` desambigua contando.

Eso no es una garantía, es una carrera. Entre el `SELECT` que cuenta y el `INSERT` que
escribe cabe otra transacción: dos pestañas publicando, o el backfill corriendo mientras
alguien publica. Con dos filas `en` del mismo post, la ficha enseña la que devuelva el
planner — un fallo que no revienta, solo miente.

`slug` es UNIQUE global, no por locale: es la dirección `hazlosano.com/<slug>`, y dos
publicaciones no pueden compartirla aunque estén en idiomas distintos.

Verificado antes de escribir esto: 0 duplicados de `(post_id, locale)` y 0 de `slug`
sobre 46 filas. Los constraints se crean sobre datos ya limpios.

────────────────────────────────────────────────────────────────────────────────
2. LOS ÍNDICES DE BÚSQUEDA
────────────────────────────────────────────────────────────────────────────────

Con 46 traducciones el planner va a seguir eligiendo seq scan, y está bien: esto no es
para hoy, es para no descubrir el problema el día que el catálogo crezca.

**Un índice GIN por idioma, parcial, y no uno solo sobre un CASE.** Esto se intentó primero
de la forma corta y NO funciona; queda escrito para que nadie la vuelva a intentar:

    CREATE INDEX … USING gin ((… to_tsvector(CASE locale WHEN 'es' THEN 'spanish'::regconfig
                                             … END, title) …))

Ese índice **se crea sin protestar y no se usa jamás**. La razón no es la expresión
indexada sino el otro lado del `@@`: la consulta analiza cada fila con el diccionario de
SU idioma, así que el `tsquery` también sale de un `CASE` sobre `locale` — es decir, la
clave de búsqueda cambia de una fila a otra. Un GIN necesita una clave fija para poder
descender por el índice; con una que depende de la fila que aún no ha leído, no hay nada
que consultar. Comprobado con `EXPLAIN` y `enable_seqscan = off`: seq scan igual.

Lo que sí funciona es partir la pregunta por idioma. Cada rama lleva su diccionario como
constante, y cada índice cubre solo las filas de ese idioma:

    WHERE (locale = 'es' AND doc_spanish @@ websearch_to_tsquery('spanish', $1))
       OR (locale = 'en' AND doc_english @@ websearch_to_tsquery('english', $1))

    → BitmapOr
        → Bitmap Index Scan on ix_translations_fts_es
        → Bitmap Index Scan on ix_translations_fts_en
        → Bitmap Index Scan on ix_translations_fts_other

**El tercer índice cubre 0 filas hoy y aun así hace falta.** Un `OR` solo puede resolverse
por índices si las tienen TODAS sus ramas: basta una sin índice para que el planner
descarte el `BitmapOr` y recorra la tabla entera. La rama de reserva —los idiomas sin
diccionario propio, que caen a `simple`— existe para que una fila en un tercer idioma no
sea invisible al buscar, que es justo el fallo que arregló
`docs/features/busqueda-entre-idiomas.md`. Sin su índice, esa rama de cortesía anularía a
las otras dos. Probado con `EXPLAIN`: con dos índices, seq scan; con los tres, `BitmapOr`.

Eso es exactamente lo que emite `PostgresSearchPostRepository`, y el planner solo usa un
índice de expresión cuando la expresión coincide **palabra por palabra**: si alguien
"simplifica" uno de los dos lados, nada falla — la búsqueda sigue devolviendo lo correcto,
solo deja de usar el índice, en silencio. Van atadas, y lo vigila
`rowConfigMatchesIndex.test.ts` en el repo comida-justa.

Un idioma nuevo pide, por tanto, dos cosas: su línea en `TEXT_SEARCH_CONFIG` y su índice
parcial aquí — más recrear `ix_translations_fts_other`, cuyo `WHERE` enumera los idiomas
que ya tienen el suyo.

El HNSW es `vector_cosine_ops` porque la consulta usa `<=>`. Con otro operador el índice
existiría y no se usaría nunca. Ese sí se comprobó que el planner lo elige.

────────────────────────────────────────────────────────────────────────────────
3. `searches`: dejar de medir contra el registro del servidor
────────────────────────────────────────────────────────────────────────────────

El puerto `ISearchReporter` existe desde el slice 4 de la búsqueda esperando esta tabla.
Hoy la medición va a `console.log` y responder "¿qué se busca que no encontramos?" es un
`grep` sobre logs que rotan.

**Sin `user_id` ni IP, a propósito.** Lo que hay que contestar es qué se busca y cuánto se
va vacío; nada de eso necesita saber quién buscó. Guardar identidad para una pregunta
agregada es recolectar por si acaso.

`empty_handed` es columna generada y no se escribe desde la app: es LA métrica, y
derivarla en la base impide que un adaptador la calcule distinto que otro.

────────────────────────────────────────────────────────────────────────────────
4. `seller_translations` y `branch_translations` — slice 5 de i18n
────────────────────────────────────────────────────────────────────────────────

`sellers.name`, `sellers.description`, `branches.name` y `branches.address` están en un
solo idioma, y son lo último del sitio que no cambia al cambiar de idioma.

Las columnas originales **no se tocan ni se vacían**: el bot de WhatsApp las lee y no
sabe de locales. La tabla nueva es aditiva, y las filas `es` se siembran copiando lo que
ya hay, así que la tabla nace consistente en vez de medio vacía esperando un backfill.

Sigue el patrón que `category_translations` ya estableció: PK compuesta `(id, locale)`,
CHECK del conjunto de locales, y CASCADE al borrar el padre.

`sellers.category` es OTRA taxonomía (valor actual 'Food') y no se toca.

Revision ID: 0029_2026_08_08
Revises: 0028_2026_07_31
Create Date: 2026-08-08

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0029_2026_08_08"
down_revision: str | None = "0028_2026_07_31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# El diccionario de cada idioma. Espejo de `TEXT_SEARCH_CONFIG` en
# `src/infra/dataAccess/searchPosts/PostgresSearchPostRepository.ts`; los dos lados tienen
# que emitir la MISMA expresión o el índice deja de usarse en silencio.
_TEXT_SEARCH_CONFIG = {"es": "spanish", "en": "english"}

# El de un idioma que no tiene el suyo: parte por espacios y no lematiza nada.
_NEUTRAL_CONFIG = "simple"

_LOCALES = tuple(_TEXT_SEARCH_CONFIG)


def _weighted_document(config: str) -> str:
    """El documento pesado de una fila, con el diccionario ya resuelto a constante.

    El título entra como `A` y el cuerpo como `B`, que es lo que hace que `ts_rank` ponga
    delante lo que coincide en el título.
    """
    return (
        f"setweight(to_tsvector('{config}', coalesce(title, '')), 'A') || "
        f"setweight(to_tsvector('{config}', coalesce(content, '')), 'B')"
    )


def upgrade() -> None:
    # ── 1. Unicidad ───────────────────────────────────────────────────────────
    # Un índice único y no un UniqueConstraint: el efecto sobre los datos es el mismo y
    # así se puede crear CONCURRENTLY el día que la tabla sea grande (hoy son 46 filas,
    # y CONCURRENTLY no cabe dentro de la transacción de Alembic).
    op.create_index(
        "ux_translations_post_locale",
        "post_translations",
        ["post_id", "locale"],
        unique=True,
    )
    op.create_index(
        "ux_translations_slug",
        "post_translations",
        ["slug"],
        unique=True,
    )

    # ── 2. Índices de búsqueda ────────────────────────────────────────────────
    # Uno por idioma y parcial: ver el punto 2 de la cabecera para por qué el índice
    # único sobre un CASE se crea pero no se usa nunca.
    for locale, config in _TEXT_SEARCH_CONFIG.items():
        op.execute(
            f"CREATE INDEX ix_translations_fts_{locale} ON post_translations "
            f"USING gin (({_weighted_document(config)})) WHERE locale = '{locale}'"
        )

    # Vacío hoy, e imprescindible: sin él la rama de reserva del OR no tiene índice y el
    # planner descarta el BitmapOr entero. Ver la cabecera.
    known = ", ".join(f"'{locale}'" for locale in _LOCALES)
    op.execute(
        f"CREATE INDEX ix_translations_fts_other ON post_translations "
        f"USING gin (({_weighted_document(_NEUTRAL_CONFIG)})) "
        f"WHERE locale NOT IN ({known})"
    )

    # `idx_translations_slug` (no único) queda cubierto por `ux_translations_slug`:
    # dos índices sobre la misma columna solo cuestan escrituras.
    op.drop_index("idx_translations_slug", table_name="post_translations")

    op.execute(
        "CREATE INDEX ix_translations_embedding ON post_translations "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # ── 3. searches ───────────────────────────────────────────────────────────
    op.create_table(
        "searches",
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        # 120 es el recorte que ya hace `normalizeTerm`; la base lo repite para que un
        # cliente que se salte el dominio no pueda meter una pared de texto.
        sa.Column("term", sa.String(length=120), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("strategy", sa.Text(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column(
            "empty_handed",
            sa.Boolean(),
            sa.Computed("result_count = 0", persisted=True),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        # Texto y no ENUM, igual que en `social_post_deliveries`: añadir una estrategia
        # no puede costar una migración. El dominio ya valida el conjunto.
        sa.CheckConstraint(
            "strategy IN ('text', 'semantic', 'none')",
            name="ck_searches_strategy",
        ),
        sa.CheckConstraint("btrim(term) <> ''", name="ck_searches_term_not_blank"),
    )
    # El informe que justifica la tabla —qué se busca que no encontramos— es
    # `WHERE empty_handed ORDER BY count(*)`, así que el índice es parcial: solo indexa
    # las filas que ese informe mira.
    op.create_index(
        "ix_searches_empty_handed",
        "searches",
        ["term"],
        postgresql_where=sa.text("empty_handed"),
    )
    op.create_index("ix_searches_created_at", "searches", [sa.text("created_at DESC")])

    # ── 4. Traducciones de tienda y sucursal ──────────────────────────────────
    locales_sql = ", ".join(f"'{locale}'" for locale in _LOCALES)

    op.create_table(
        "seller_translations",
        sa.Column("seller_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["seller_id"], ["sellers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("seller_id", "locale"),
        sa.CheckConstraint(f"locale IN ({locales_sql})", name="ck_seller_tr_locale"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_seller_tr_name_not_blank"),
    )
    op.create_index("ix_seller_translations_locale", "seller_translations", ["locale"])

    op.create_table(
        "branch_translations",
        sa.Column("branch_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("branch_id", "locale"),
        sa.CheckConstraint(f"locale IN ({locales_sql})", name="ck_branch_tr_locale"),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_branch_tr_name_not_blank"),
        sa.CheckConstraint("btrim(address) <> ''", name="ck_branch_tr_address_not_blank"),
    )
    op.create_index("ix_branch_translations_locale", "branch_translations", ["locale"])

    # Siembra del español copiando lo que ya existe. Una sentencia por execute: asyncpg
    # rechaza varios comandos en una prepared statement.
    op.execute(
        "INSERT INTO seller_translations (seller_id, locale, name, description) "
        "SELECT id, 'es', name, description FROM sellers WHERE btrim(name) <> ''"
    )
    op.execute(
        "INSERT INTO branch_translations (branch_id, locale, name, address) "
        "SELECT id, 'es', name, address FROM branches "
        "WHERE btrim(name) <> '' AND btrim(address) <> ''"
    )


def downgrade() -> None:
    op.drop_index("ix_branch_translations_locale", table_name="branch_translations")
    op.drop_table("branch_translations")
    op.drop_index("ix_seller_translations_locale", table_name="seller_translations")
    op.drop_table("seller_translations")

    op.drop_index("ix_searches_created_at", table_name="searches")
    op.drop_index("ix_searches_empty_handed", table_name="searches")
    op.drop_table("searches")

    op.execute("DROP INDEX IF EXISTS ix_translations_embedding")
    op.execute("DROP INDEX IF EXISTS ix_translations_fts_other")
    for locale in _LOCALES:
        op.execute(f"DROP INDEX IF EXISTS ix_translations_fts_{locale}")
    op.create_index("idx_translations_slug", "post_translations", ["slug"])

    op.drop_index("ux_translations_slug", table_name="post_translations")
    op.drop_index("ux_translations_post_locale", table_name="post_translations")
