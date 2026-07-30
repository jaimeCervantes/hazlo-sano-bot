"""Centraliza la taxonomía de categorías en la base

Slice 1 de docs/features/taxonomia-centralizada.md (repo comida-justa). Hoy la taxonomía vive
triplicada a mano — claves tipadas en comida-justa, un espejo solo en español en el miniapp de
Telegram, y strings opacos aquí — y nada obliga a que las copias coincidan. El fallo es mudo:
una clave desincronizada no rompe nada, solo hace que la etiqueta desaparezca.

Tres tablas y una vista:

- `categories`: categorías Y subcategorías en la misma tabla, auto-referenciada por
  `parent_key`. La jerarquía no estaba modelada en ningún lado: nada decía que `jugos`
  pertenece a `alimentacion`.
- `category_translations`: la etiqueta por locale. `posts` guarda la clave, nunca la
  etiqueta, así que la misma publicación se lee "Jugos" en es y "Juices" en en.
- `category_aliases`: sinónimos de BÚSQUEDA, no deuda heredada. Hoy no existen en
  ninguna parte, y por eso `?q=pan`, `?q=bread` y `?q=zumo` devuelven cero.
- `category_labels`: la vista que consumen los tres repos. 7 claves x 2 locales = 14
  filas, así que se cachea entera en memoria en vez de hacer un JOIN por request.

Decisiones que no son obvias:

- **`key` de texto como PK, no un uuid.** `posts.category` sigue guardando `jugos`, legible y
  compatible con las consultas que ya existen en los tres repos. Renombrar sigue siendo barato
  gracias a `ON UPDATE CASCADE`. Un uuid habría obligado a un JOIN en cada consulta.
- **El FK sobre `sub_category` es COMPUESTO** `(sub_category, category) -> (key, parent_key)`:
  no basta con que la subcategoría exista, tiene que colgar precisamente de esa categoría.
  Hoy nada impide guardar una combinación imposible.
- **La profundidad la impone un trigger**, no un CHECK: un CHECK no puede consultar otra fila.
- **El gate de verificación aborta en vez de poner NULL.** Poner NULL sacaría a un producto real
  del filtro y del texto del embedding sin dejar rastro — justo el modo de fallo mudo que esta
  migración elimina.

Sobre los datos: `posts` se verificó limpio antes de escribir esto (14 productos, todos
`alimentacion`, 0 claves fuera de la allowlist, 0 subcategorías huérfanas), así que los pasos de
normalización son no-op hoy y existen como red. Nada se modifica; solo se agregan constraints.

`sellers.category` es OTRA taxonomía (valor actual 'Food') y no se toca.

Revision ID: 0026_2026_07_28
Revises: 0025_2026_07_25
Create Date: 2026-07-28 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0026_2026_07_28"
down_revision: str | None = "0025_2026_07_25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# ── Normalización ────────────────────────────────────────────────────────────
# `translate`, `lower` y `btrim` son IMMUTABLE, así que la función puede usarse en columnas
# generadas e índices. `unaccent()` NO sirve aquí: es STABLE porque depende del diccionario.
# Es la versión SQL de `legacyLabelToKey` (comida-justa) y de `normalizeKey` (miniapp): una sola
# definición para los tres repos.
CATEGORY_NORMALIZE = """
CREATE OR REPLACE FUNCTION category_normalize(value text)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
PARALLEL SAFE
AS $$
    SELECT lower(
             btrim(
               translate(
                 value,
                 'áàäâãéèëêíìïîóòöôõúùüûñçÁÀÄÂÃÉÈËÊÍÌÏÎÓÒÖÔÕÚÙÜÛÑÇ',
                 'aaaaaeeeeiiiiooooouuuuncAAAAAEEEEIIIIOOOOOUUUUNC'
               )
             )
           );
$$;
"""

# ── Profundidad ──────────────────────────────────────────────────────────────
# Un CHECK no puede consultar otra fila, así que el invariante "el catálogo es de dos niveles"
# solo puede vivir en un trigger. Sin él se podría insertar un tercer nivel y los tres
# consumidores tendrían que manejar una profundidad que nadie diseñó.
ASSERT_DEPTH = """
CREATE OR REPLACE FUNCTION categories_assert_depth()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    parent_level smallint;
BEGIN
    IF NEW.parent_key IS NULL THEN
        RETURN NEW;
    END IF;

    SELECT level INTO parent_level
    FROM   categories
    WHERE  key = NEW.parent_key;

    IF parent_level IS DISTINCT FROM 1 THEN
        RAISE EXCEPTION
            'categories: "%" no puede colgar de "%": el catálogo es de dos niveles',
            NEW.key, NEW.parent_key
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;
"""

ASSERT_DEPTH_TRIGGER = """
CREATE TRIGGER trg_categories_depth
    BEFORE INSERT OR UPDATE OF parent_key, level ON categories
    FOR EACH ROW
    EXECUTE FUNCTION categories_assert_depth();
"""

# ── Vista de lectura ─────────────────────────────────────────────────────────
# El único contrato que consumen los tres repos. 14 filas: cabe entera en memoria, por eso la
# estrategia es "una consulta cada N minutos" y no "un JOIN por request".
CATEGORY_LABELS_VIEW = """
CREATE OR REPLACE VIEW category_labels AS
    SELECT c.key,
           c.parent_key,
           c.level,
           c.is_active,
           c.sort_order,
           t.locale,
           t.label,
           t.label_normalized
    FROM   categories c
    JOIN   category_translations t ON t.category_key = c.key;
"""

# ── Consulta por subárbol ────────────────────────────────────────────────────
# Pedir `alimentacion` trae también sus hijas; pedir `jugos` trae solo `jugos`. Con la jerarquía
# sin modelar esto era irrelevante (todo es `alimentacion`); modelada, "categoría" pasa a
# significar "rama del catálogo".
CATEGORY_SUBTREE_KEYS = """
CREATE OR REPLACE FUNCTION category_subtree_keys(p_key text)
RETURNS TABLE (key text)
LANGUAGE sql
STABLE
PARALLEL SAFE
AS $$
    SELECT c.key
    FROM   categories c
    WHERE  c.is_active
      AND  (c.key = p_key OR c.parent_key = p_key);
$$;
"""

# ── Consulta por texto ───────────────────────────────────────────────────────
# Hoy el fallback ILIKE de los dos repos lectores compara la frase del usuario contra la CLAVE,
# así que `?q=panadería` no encuentra nada: el acento basta. Aquí se compara contra la etiqueta
# de cualquier idioma, los alias y la clave, todo normalizado.
CATEGORY_KEYS_MATCHING = """
CREATE OR REPLACE FUNCTION category_keys_matching(p_query text)
RETURNS TABLE (key text)
LANGUAGE sql
STABLE
PARALLEL SAFE
AS $$
    WITH q AS (SELECT category_normalize(p_query) AS needle)
    SELECT DISTINCT c.key
    FROM   categories c, q
    WHERE  c.is_active
      AND  q.needle <> ''
      AND  (
             EXISTS (
               SELECT 1 FROM category_translations t
               WHERE  t.category_key = c.key
                 AND  t.label_normalized LIKE '%' || q.needle || '%'
             )
             OR EXISTS (
               SELECT 1 FROM category_aliases a
               WHERE  a.category_key = c.key
                 AND  a.alias_normalized LIKE '%' || q.needle || '%'
             )
             OR category_normalize(c.key) LIKE '%' || q.needle || '%'
           );
$$;
"""

# ── Limpieza idempotente ─────────────────────────────────────────────────────
# Hoy afecta 0 filas (`posts` se verificó limpio). Existe como red por si algo se escribe a mano
# entre hoy y el despliegue. La resolución de alias NO se hace aquí: la tabla legacy `products`
# está fuera de alcance y sus datos ya viven en `posts`.
#
# Cada `op.execute()` lleva UN solo comando: el driver es asyncpg, que ejecuta por prepared
# statement y rechaza varios comandos en una misma sentencia
# (`cannot insert multiple commands into a prepared statement`).
NORMALIZE_POSTS_CATEGORY = """
UPDATE posts
SET    category = category_normalize(category)
WHERE  category IS NOT NULL
  AND  category <> category_normalize(category);
"""

NORMALIZE_POSTS_SUB_CATEGORY = """
UPDATE posts
SET    sub_category = category_normalize(sub_category)
WHERE  sub_category IS NOT NULL
  AND  sub_category <> category_normalize(sub_category);
"""

# La categoría de una publicación ES el padre de su subcategoría. Repararlo aquí evita que el FK
# compuesto rechace filas por una incoherencia que la base puede resolver sola.
REPAIR_HIERARCHY = """
UPDATE posts p
SET    category = c.parent_key
FROM   categories c
WHERE  c.key = p.sub_category
  AND  p.category IS DISTINCT FROM c.parent_key;
"""

# ── Gate de verificación ─────────────────────────────────────────────────────
# Aborta ANTES de tocar constraints, listando las claves ofensivas. Poner NULL en silencio
# sacaría un producto real del filtro y del texto del embedding sin dejar rastro.
ASSERT_NO_ORPHAN_KEYS = """
DO $$
DECLARE
    offenders text;
BEGIN
    SELECT string_agg(DISTINCT format('%s=%L', col, value), ', ')
    INTO   offenders
    FROM (
        SELECT 'category' AS col, p.category AS value
        FROM   posts p
        WHERE  p.category IS NOT NULL
          AND  NOT EXISTS (SELECT 1 FROM categories c WHERE c.key = p.category)
        UNION ALL
        SELECT 'sub_category', p.sub_category
        FROM   posts p
        WHERE  p.sub_category IS NOT NULL
          AND  NOT EXISTS (SELECT 1 FROM categories c WHERE c.key = p.sub_category)
    ) x;

    IF offenders IS NOT NULL THEN
        RAISE EXCEPTION
            'Hay claves de categoría fuera del catálogo: %. Siémbralas en categories '
            '(o su alias en category_aliases) antes de agregar los FK.', offenders;
    END IF;
END;
$$;
"""


# ── Seed ─────────────────────────────────────────────────────────────────────
# `sort_order` reproduce el orden canónico de POST_SUB_CATEGORIES en comida-justa
# (src/domain/entities/post/category.ts), que es el que pinta hoy el selector de /publicar.
CATEGORIES: tuple[tuple[str, str | None, int, int], ...] = (
    ("alimentacion", None, 1, 10),
    ("jugos", "alimentacion", 2, 10),
    ("platillos", "alimentacion", 2, 20),
    ("bebidas", "alimentacion", 2, 30),
    ("panaderia", "alimentacion", 2, 40),
    ("abarrotes", "alimentacion", 2, 50),
    ("untables", "alimentacion", 2, 60),
)

# Copia literal de CATEGORY_LABELS / SUB_CATEGORY_LABELS en
# comida-justa/src/infra/UI/labels/postCategoryLabels.ts
TRANSLATIONS: tuple[tuple[str, str, str], ...] = (
    ("alimentacion", "es", "Alimentación"),
    ("alimentacion", "en", "Food"),
    ("jugos", "es", "Jugos"),
    ("jugos", "en", "Juices"),
    ("platillos", "es", "Platillos"),
    ("platillos", "en", "Dishes"),
    ("bebidas", "es", "Bebidas"),
    ("bebidas", "en", "Drinks"),
    ("panaderia", "es", "Panadería"),
    ("panaderia", "en", "Bakery"),
    ("abarrotes", "es", "Abarrotes"),
    ("abarrotes", "en", "Groceries"),
    ("untables", "es", "Untables"),
    ("untables", "en", "Spreads"),
)

# Son los términos que un usuario teclea de verdad. No hace falta sembrar variantes ortográficas
# ("Comidas", "COMIDAS", "comídas"): `alias_normalized` ya las colapsa a una sola fila.
ALIASES: tuple[tuple[str, str, str], ...] = (
    ("comidas", "platillos", "la clave se llamaba así antes de renombrarse"),
    ("comida", "platillos", "singular"),
    ("platillo", "platillos", "singular"),
    ("dish", "platillos", "inglés"),
    ("meal", "platillos", "inglés"),
    ("pan", "panaderia", "el producto por el que se busca la categoría"),
    ("panes", "panaderia", "plural"),
    ("bread", "panaderia", "inglés"),
    ("jugo", "jugos", "singular"),
    ("zumo", "jugos", "variante regional"),
    ("juice", "jugos", "inglés"),
    ("bebida", "bebidas", "singular"),
    ("drink", "bebidas", "inglés"),
    ("abarrote", "abarrotes", "singular"),
    ("grocery", "abarrotes", "inglés"),
    ("cremas", "untables", "se descartó como clave por ambigüedad con lácteo"),
    ("crema", "untables", "singular"),
    ("untable", "untables", "singular"),
    ("spread", "untables", "inglés"),
    ("alimento", "alimentacion", "singular"),
    ("alimentos", "alimentacion", "plural"),
    ("food", "alimentacion", "inglés"),
)


def _seed() -> None:
    categories = sa.table(
        "categories",
        sa.column("key", sa.Text),
        sa.column("parent_key", sa.Text),
        sa.column("level", sa.SmallInteger),
        sa.column("sort_order", sa.Integer),
    )
    translations = sa.table(
        "category_translations",
        sa.column("category_key", sa.Text),
        sa.column("locale", sa.Text),
        sa.column("label", sa.Text),
    )
    aliases = sa.table(
        "category_aliases",
        sa.column("alias", sa.Text),
        sa.column("category_key", sa.Text),
        sa.column("note", sa.Text),
    )

    # Las raíces primero: el FK auto-referenciado exige que el padre exista.
    op.bulk_insert(
        categories,
        [
            {"key": key, "parent_key": parent, "level": level, "sort_order": order}
            for key, parent, level, order in CATEGORIES
            if parent is None
        ],
    )
    op.bulk_insert(
        categories,
        [
            {"key": key, "parent_key": parent, "level": level, "sort_order": order}
            for key, parent, level, order in CATEGORIES
            if parent is not None
        ],
    )
    op.bulk_insert(
        translations,
        [
            {"category_key": key, "locale": locale, "label": label}
            for key, locale, label in TRANSLATIONS
        ],
    )
    op.bulk_insert(
        aliases,
        [
            {"alias": alias, "category_key": key, "note": note}
            for alias, key, note in ALIASES
        ],
    )


def upgrade() -> None:
    op.execute(CATEGORY_NORMALIZE)

    # ── categories ───────────────────────────────────────────────────
    op.create_table(
        "categories",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("parent_key", sa.Text(), nullable=True),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name="categories_pkey"),
        sa.ForeignKeyConstraint(
            ["parent_key"],
            ["categories.key"],
            name="fk_categories_parent",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "key ~ '^[a-z0-9]+(_[a-z0-9]+)*$'",
            name="ck_categories_key_shape",
        ),
        sa.CheckConstraint("level IN (1, 2)", name="ck_categories_level"),
        sa.CheckConstraint(
            "(level = 1 AND parent_key IS NULL) OR (level = 2 AND parent_key IS NOT NULL)",
            name="ck_categories_hierarchy",
        ),
        sa.CheckConstraint(
            "parent_key IS DISTINCT FROM key",
            name="ck_categories_not_self_parent",
        ),
    )
    op.create_index(
        "ix_categories_parent", "categories", ["parent_key"], unique=False
    )
    op.create_index(
        "ix_categories_active",
        "categories",
        ["key"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )

    op.execute(ASSERT_DEPTH)
    op.execute(ASSERT_DEPTH_TRIGGER)

    # ── category_translations ────────────────────────────────────────
    op.create_table(
        "category_translations",
        sa.Column("category_key", sa.Text(), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        # `label_normalized` es lo que arregla la búsqueda: "panadería" normaliza a `panaderia`
        # y hace match contra la etiqueta guardada "Panadería".
        sa.Column(
            "label_normalized",
            sa.Text(),
            sa.Computed("category_normalize(label)", persisted=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "category_key", "locale", name="category_translations_pkey"
        ),
        sa.ForeignKeyConstraint(
            ["category_key"],
            ["categories.key"],
            name="fk_category_translations_category",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("locale IN ('es', 'en')", name="ck_category_translations_locale"),
        sa.CheckConstraint("btrim(label) <> ''", name="ck_category_translations_label_not_blank"),
    )
    op.create_index("ix_category_translations_locale", "category_translations", ["locale"], unique=False)
    op.create_index(
        "ix_category_translations_label_norm",
        "category_translations",
        ["label_normalized"],
        unique=False,
    )

    # ── category_aliases ─────────────────────────────────────────────
    op.create_table(
        "category_aliases",
        sa.Column("alias", sa.Text(), nullable=False),
        sa.Column(
            "alias_normalized",
            sa.Text(),
            sa.Computed("category_normalize(alias)", persisted=True),
            nullable=True,
        ),
        sa.Column("category_key", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("alias", name="category_aliases_pkey"),
        sa.ForeignKeyConstraint(
            ["category_key"],
            ["categories.key"],
            name="fk_category_aliases_category",
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
    )
    # La resolución alias -> clave tiene que ser determinista.
    op.create_index(
        "ux_category_aliases_normalized", "category_aliases", ["alias_normalized"], unique=True
    )
    op.create_index(
        "ix_category_aliases_category", "category_aliases", ["category_key"], unique=False
    )

    _seed()

    op.execute(CATEGORY_LABELS_VIEW)
    op.execute(CATEGORY_SUBTREE_KEYS)
    op.execute(CATEGORY_KEYS_MATCHING)

    # ── a partir de aquí se toca `posts` ─────────────────────────────────────
    op.execute(NORMALIZE_POSTS_CATEGORY)
    op.execute(NORMALIZE_POSTS_SUB_CATEGORY)
    op.execute(REPAIR_HIERARCHY)
    op.execute(ASSERT_NO_ORPHAN_KEYS)

    # Respalda el FK compuesto: `key` ya es PK, así que la pareja es única trivialmente, pero
    # PostgreSQL exige un índice único explícito sobre las columnas referenciadas.
    op.create_unique_constraint(
        "ux_categories_key_parent", "categories", ["key", "parent_key"]
    )

    op.create_foreign_key(
        "fk_posts_category",
        "posts",
        "categories",
        ["category"],
        ["key"],
        onupdate="CASCADE",
        ondelete="RESTRICT",
    )
    # No basta con que la subcategoría exista: tiene que colgar de esa categoría.
    op.create_foreign_key(
        "fk_posts_sub_category_under_category",
        "posts",
        "categories",
        ["sub_category", "category"],
        ["key", "parent_key"],
        onupdate="CASCADE",
        ondelete="RESTRICT",
    )
    # MATCH SIMPLE no valida cuando alguna columna del FK compuesto es NULL; sin este CHECK,
    # una subcategoría sin categoría pasaría sin que nadie la mire.
    op.create_check_constraint(
        "ck_posts_sub_requires_category",
        "posts",
        "sub_category IS NULL OR category IS NOT NULL",
    )
    # Lo necesita el CASCADE al renombrar una clave.
    op.create_index(
        "ix_posts_sub_category_category", "posts", ["sub_category", "category"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_posts_sub_category_category", table_name="posts")
    op.drop_constraint("ck_posts_sub_requires_category", "posts", type_="check")
    op.drop_constraint("fk_posts_sub_category_under_category", "posts", type_="foreignkey")
    op.drop_constraint("fk_posts_category", "posts", type_="foreignkey")
    op.drop_constraint(
        "ux_categories_key_parent", "categories", type_="unique"
    )

    op.execute("DROP FUNCTION IF EXISTS category_keys_matching(text);")
    op.execute("DROP FUNCTION IF EXISTS category_subtree_keys(text);")
    op.execute("DROP VIEW IF EXISTS category_labels;")

    op.drop_table("category_aliases")
    op.drop_table("category_translations")

    op.execute("DROP TRIGGER IF EXISTS trg_categories_depth ON categories;")
    op.execute("DROP FUNCTION IF EXISTS categories_assert_depth();")
    op.drop_table("categories")

    op.execute("DROP FUNCTION IF EXISTS category_normalize(text);")
