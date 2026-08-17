"""El recorrido de una publicación

Slice 2 de docs/features/cuatro-pilares-vivos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
El slice 1 dejó que una publicación diga CUÁNDO ocurre. Un grupo que corre
necesita además decir POR DÓNDE, y eso no cabe en nada de lo que hay:
`branches.location` es un `POINT` —sirve para el punto de reunión— y una ruta es
una línea.

Quien corre ya tiene su recorrido en Strava, Garmin o Wikiloc. Exporta un `.gpx`
y lo sube; el sitio lo lee, lo dibuja y dice cuántos kilómetros son. Eso es lo
que permite aplazar el editor de mapa, que es la parte cara de la feature.

TABLA APARTE, Y AQUÍ SÍ ES 1:1
───────────────────────────────────────────────────────────────────────────────
El criterio del slice 1 de moderación fue "estado actual en la fila, recorrido
en su tabla", y aquello era por cardinalidad (1:N). Esto es 1:1 —una publicación
tiene como mucho un recorrido— así que la razón es otra: **el tamaño**.

Una ruta de 2.000 puntos son ~32 KB. Es, con diferencia, el valor más grande del
esquema, y `posts` es la tabla más consultada del sitio: la leen el feed, la
búsqueda, el sitemap, la tienda, el carrito y el chatbot. Postgres la sacaría a
TOAST y no la traería salvo que se pida, así que el daño sería pequeño — pero
"pequeño y evitable" sigue siendo evitable, y solo una fracción de las
publicaciones va a tener ruta.

`post_id` ES LA CLAVE PRIMARIA
───────────────────────────────────────────────────────────────────────────────
No hay `id` propio. Que la clave primaria sea el `post_id` es lo que impone el
1:1 sin necesidad de un UNIQUE aparte: dos recorridos para la misma publicación
no son un caso a resolver más tarde, son un imposible.

LOS METROS SE GUARDAN, NO SE CALCULAN AL LEER
───────────────────────────────────────────────────────────────────────────────
`ST_Length` sobre una geografía es barato para una fila y no tanto para un
listado de nueve, cada una con miles de puntos. Se calcula una vez al subir el
archivo y se guarda, igual que `post_media.width/height` se miden una vez y no
en cada pintada.

Y se calcula sobre **todos** los puntos del archivo, antes de reducirlos para
dibujar: quien corre sabe si su ruta son 8 km o 7,6, y encoger el número con
cada punto descartado sería mentirle. El dibujo solo tiene que parecerse; el
número tiene que ser fiel.

`geography` Y NO `geometry`, COMO `branches.location`
───────────────────────────────────────────────────────────────────────────────
Mismo tipo y mismo SRID que la columna que ya existe, para que las funciones que
el sitio ya usa (`ST_DWithin`, `ST_Distance`, que sobre `geography` hablan en
metros) sirvan igual el día que alguien pregunte "¿qué rutas pasan cerca de mí?".
Ese día es la razón de que esto sea PostGIS y no un JSON de coordenadas.

SIN ÍNDICE ESPACIAL, Y DICHO EN VOZ ALTA
───────────────────────────────────────────────────────────────────────────────
Un GIST sobre la geografía es lo que haría rápida esa consulta de cercanía —que
todavía no existe—. Hoy la única lectura es "dame el recorrido de ESTA
publicación", que se resuelve por la clave primaria. El índice se añade con la
consulta que lo justifique, no antes.

Por eso `spatial_index=False` va **explícito**: GeoAlchemy2 crea uno por omisión
—así apareció el de `branches.location`, sin que ninguna migración lo pidiera— y
un índice implícito que contradiga este párrafo es peor que cualquiera de las dos
decisiones. Quien lo quiera, que lo escriba.

Revision ID: 0043_2026_08_16
Revises: 0042_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa
from geoalchemy2 import Geography

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0043_2026_08_16"
down_revision: str | None = "0042_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROUTES = "post_routes"
_POSITIVE_LENGTH = "post_routes_length_is_positive"


def upgrade() -> None:
    op.create_table(
        _ROUTES,
        # La publicación ES la clave: 1:1 impuesto por la forma de la tabla.
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "path",
            Geography(geometry_type="LINESTRING", srid=4326, spatial_index=False),
            nullable=False,
        ),
        # Medidos sobre el archivo completo, antes de reducir para dibujar.
        sa.Column("length_meters", sa.Integer(), nullable=False),
        # Cuántos puntos traía el original: para saber cuánto se redujo sin
        # tener que volver a abrir el archivo, que ya no se guarda.
        sa.Column("source_points", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Una ruta de cero metros es un punto repetido, no un recorrido.
        sa.CheckConstraint("length_meters > 0", name=_POSITIVE_LENGTH),
    )


def downgrade() -> None:
    op.drop_table(_ROUTES)
