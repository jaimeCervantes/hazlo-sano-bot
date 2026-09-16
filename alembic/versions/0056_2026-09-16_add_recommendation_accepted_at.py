"""Cuándo la persona pidió el catálogo

Slice 1 de catálogo a petición: docs/features/catalog-on-request.md

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Hasta hoy, una consulta de pilar terminaba en un volcado de fichas de producto
que nadie había pedido. `product_recommendations` guarda esas sesiones, y por
eso no sabe distinguir lo único que importa saber ahora: si la persona quería
el catálogo o si simplemente se lo mandamos.

Desde este slice el bot **pregunta** antes de buscar. La pregunta necesita una
respuesta que sobreviva al mensaje siguiente, y ese es todo el cambio.

QUÉ SIGNIFICA CADA VALOR
───────────────────────────────────────────────────────────────────────────────
    NULL       →  se ofreció buscar y todavía nadie contestó. Un «sí» dentro de
                  la hora siguiente dispara la búsqueda con la consulta
                  original, que ya está en `query`.
    con fecha  →  la persona pidió el catálogo (o se le entregó sin preguntar,
                  que es el caso de todo lo anterior a esta migración).

EL RELLENO NO ES COSMÉTICO
───────────────────────────────────────────────────────────────────────────────
Sin él, cada sesión anterior quedaría «ofrecida y sin contestar», y el primer
«sí» de esas personas —en otra conversación, semanas después— reabriría una
búsqueda de hace meses. Aquellas sesiones se entregaron sin preguntar nada: su
aceptación es su creación, y eso es lo que escribe el UPDATE.

Se rellena con `created_at` y no con `now()` porque `now()` afirmaría que todo
el histórico se aceptó el día del despliegue, que es falso y además arruinaría
la métrica que esta columna existe para dar: cuánta gente pide el catálogo
cuando se le pregunta.

POR QUÉ UNA FECHA Y NO UN BOOLEANO
───────────────────────────────────────────────────────────────────────────────
Es la misma forma de `user_practices.stopped_at` (0053) y de las columnas de
moderación (0040): el hecho lleva su cuándo pegado. Un booleano diría que se
aceptó; la fecha dice además cuánto tardó en aceptarse, que es lo que permitirá
saber si la pregunta se contesta en el momento o al día siguiente.

QUÉ NO HACE
───────────────────────────────────────────────────────────────────────────────
No registra el rechazo. Un «no» explícito deja la oferta caducar sola, porque
distinguir un no de un cambio de tema obliga a confiar en la clasificación del
modelo, y eso merece decidirse aparte (ver «Pendiente de decisión» en el
documento del slice).

Revision ID: 0056_2026_09_16
Revises: 0055_2026_09_07
Create Date: 2026-09-16

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0056_2026_09_16"
down_revision: str | None = "0055_2026_09_07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "product_recommendations"
_COLUMN = "accepted_at"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column(_COLUMN, sa.TIMESTAMP(timezone=True), nullable=True))

    # Lo de antes se entregó sin preguntar: su aceptación es su creación.
    op.execute(
        sa.text(f"UPDATE {_TABLE} SET {_COLUMN} = created_at WHERE {_COLUMN} IS NULL")  # noqa: S608 - identificadores fijos
    )


def downgrade() -> None:
    op.drop_column(_TABLE, _COLUMN)
