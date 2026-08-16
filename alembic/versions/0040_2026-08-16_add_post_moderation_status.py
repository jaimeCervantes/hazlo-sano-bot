"""Estado de moderación de las publicaciones

Slice 1 de docs/features/filtro-al-publicar.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Cualquiera con sesión de Google publica en vivo y al instante, y nada mira de qué
habla el texto. `PostValidator` valida FORMA —largos mínimos, precio mayor a cero
en un producto, media con URL y tipo— pero un «vendo mi Tsuru 2015» entra igual
que una receta, y en el mismo segundo se indexa para el chatbot y se traduce.

Y no hay forma de bajarlo. Hoy quitar una publicación de la vista significa
entrar a la base a mano: no existe columna que diga «esto no se enseña», así que
tampoco existe pantalla que lo haga.

Inventario del 2026-08-16: 27 publicaciones, 17 productos y 10 anuncios. Ninguna
ha habido que bajar todavía. La columna llega antes de que haga falta, que es
cuando sale barato.

TRES ESTADOS, Y `published` POR OMISIÓN
───────────────────────────────────────────────────────────────────────────────
`published` es lo que pasó la revisión o lo que un admin aprobó; `in_review` es
lo que no se pudo revisar —el clasificador del slice 2 no contestó— o lo que
alguien denunció; `rejected` es lo que se dijo que no.

El `server_default='published'` es lo que hace que esta migración no cambie nada
al aplicarse: las 27 filas existentes quedan visibles, y sobre todo **cualquier
INSERT que no conozca la columna sigue funcionando**. Eso importa aquí más que de
costumbre, porque a `posts` le escriben dos procesos: el sitio y este backend.
El bot puede seguir insertando sin enterarse de que la columna existe.

NO SE REVISA NADA HACIA ATRÁS
───────────────────────────────────────────────────────────────────────────────
Se consideró pasar las 27 por el clasificador dentro de la propia migración. Se
descartó por dos razones: una migración que llama a una API externa no es
reversible ni repetible, y el prompt del slice 2 todavía no existe, así que sería
juzgar el catálogo entero con un clasificador de estreno. Repasarlas es un script
aparte, que se corre cuando el prompt ya esté afinado y cuyo resultado se mira
antes de escribirlo.

`text` + CHECK, NO UN ENUM DE POSTGRES
───────────────────────────────────────────────────────────────────────────────
Es la forma que ya tienen las otras columnas de clasificación de `posts` —`kind`,
`origin`, `category`— que son `text` validado por la app. El CHECK está para que
la base no acepte un valor inventado; el ENUM se descartó porque añadir un estado
obliga a `ALTER TYPE` y a coordinar dos repositorios para algo que hoy no lo
necesita.

`moderation_reason` VA EN ESTA MIGRACIÓN AUNQUE LA USE EL SLICE 2
───────────────────────────────────────────────────────────────────────────────
El slice 1 es el panel manual y no necesita el motivo. Se añade igual: es una
columna nullable y aditiva, y hacer dos migraciones sobre una base compartida
cuando cabe una sola es peor que llevar una columna vacía unos días.

**No lleva CHECK a propósito**, al revés que el estado. La lista de motivos
(`off_topic`, `health_claim`, `spam`, `offensive`, `restricted_product`) va a
moverse conforme se vea qué intenta colarse de verdad; la lista de estados no.
Lo que cambia vive en la app, lo que no cambia lo impone la base — el mismo
criterio por el que `origin` es `text` (ver docs/features/productores-locales.md).

Y guarda SIEMPRE un código de la app, nunca la explicación que redactó Gemini:
el texto que se le enseña a la persona sale del catálogo de i18n. Que el modelo
escriba en una columna que luego se pinta sería dejar que el contenido de un
desconocido dicte lo que el sitio dice.

SIN `moderated_by`
───────────────────────────────────────────────────────────────────────────────
«¿Quién bajó esto?» no lo pregunta ninguna pantalla todavía, y ser admin en el
sitio no es un rol en la base: es un correo en la variable de entorno
`HAZLO_SANO_ADMIN_EMAILS`. Una FK a `users` guardaría con precisión algo que la
aplicación aún no modela. El día que haya dos personas moderando, esa columna
—o una tabla de histórico como la 0039— se añade sabiendo ya qué se pregunta.

EL ÍNDICE ES PARCIAL, Y AL REVÉS DE LO QUE PARECE
───────────────────────────────────────────────────────────────────────────────
La consulta frecuente es el feed, que pide `= 'published'`, y ahí un índice no
sirve para nada: casi todas las filas cumplen, así que el planner va a preferir
el recorrido secuencial de siempre. La consulta que sí se beneficia es la rara —
el panel de moderación, que pide lo que NO está publicado— y esa toca una
fracción diminuta de la tabla.

Por eso el índice es parcial sobre `<> 'published'`: pesa casi nada, no estorba
a las escrituras y responde exactamente la consulta que sin él tendría que
recorrer la tabla entera.

Revision ID: 0040_2026_08_16
Revises: 0039_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040_2026_08_16"
down_revision: str | None = "0039_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_STATUS = "moderation_status"
_REASON = "moderation_reason"
_REVIEWED_AT = "moderation_reviewed_at"

_STATUS_CHECK = "posts_moderation_status_allowed"
_PENDING_INDEX = "ix_posts_moderation_pending"

_ALLOWED_STATUSES = ("published", "in_review", "rejected")


def upgrade() -> None:
    op.add_column(
        _POSTS,
        sa.Column(
            _STATUS,
            sa.Text(),
            nullable=False,
            # Lo que hace que aplicar esto no cambie nada: las 27 filas de hoy
            # quedan visibles y quien inserte sin conocer la columna sigue igual.
            server_default=sa.text("'published'"),
        ),
    )

    # Nulo mientras no haya nada que explicar. Guarda un código de la app
    # (`off_topic`, `health_claim`, …), jamás texto redactado por el modelo.
    op.add_column(_POSTS, sa.Column(_REASON, sa.Text(), nullable=True))

    # Cuándo se fijó el estado actual. Nulo en todo lo anterior a esta migración:
    # no se sabe, y `now()` sería inventarse que se revisaron hoy.
    op.add_column(
        _POSTS,
        sa.Column(_REVIEWED_AT, sa.TIMESTAMP(timezone=True), nullable=True),
    )

    op.create_check_constraint(
        _STATUS_CHECK,
        _POSTS,
        sa.column(_STATUS).in_(_ALLOWED_STATUSES),
    )

    # Parcial a propósito: sirve al panel (lo no publicado, poquísimas filas) y
    # no al feed, que pide `= 'published'` y no se beneficiaría de ningún índice.
    op.create_index(
        _PENDING_INDEX,
        _POSTS,
        [_STATUS],
        postgresql_where=sa.text(f"{_STATUS} <> 'published'"),
    )


def downgrade() -> None:
    op.drop_index(_PENDING_INDEX, table_name=_POSTS)
    op.drop_constraint(_STATUS_CHECK, _POSTS, type_="check")
    op.drop_column(_POSTS, _REVIEWED_AT)
    op.drop_column(_POSTS, _REASON)
    op.drop_column(_POSTS, _STATUS)
