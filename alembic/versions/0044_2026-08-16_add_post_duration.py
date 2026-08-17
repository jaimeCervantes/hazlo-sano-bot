"""Cuánto dura un servicio

Slice 3 de docs/features/cuatro-pilares-vivos.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Los pilares tienen ya publicaciones que OCURREN (`evento`, slice 1) y que se
pueden recorrer (la ruta, slice 2). Falta lo que se HACE: la consulta
nutricional, el masaje, la sesión con el quiropráctico, el entrenador.

Hoy eso solo se puede fingir con `producto`, y mentir tiene precio: a un producto
se le exige procedencia —"¿lo haces o lo revendes?"— y un masaje siempre lo das
tú, así que el vendedor rellena un campo vacío de significado para poder publicar.

CUÁNTO DURA NO ES ADORNO: ES LO QUE DEFINIRÁ EL HUECO
───────────────────────────────────────────────────────────────────────────────
Un servicio se agenda, y agendar es repartir el tiempo del proveedor. La duración
es lo que convierte "las 9:00" en "de 9:00 a 9:45", o sea lo que permite que dos
citas no se pisen.

Se pide **ahora**, en el slice del servicio, y no cuando llegue la agenda: si se
dejara para entonces, el día que se construya habría servicios publicados sin
duración y habría que perseguir a sus dueños para que la completaran. Que nazcan
con ella cuesta un campo más en el formulario hoy y evita una migración de datos
mañana.

Y además sirve por sí sola: "Consulta de 45 minutos" le dice a quien la pide
cuánto tiene que apartar, sin que exista ninguna agenda.

MINUTOS ENTEROS, Y NULLABLE
───────────────────────────────────────────────────────────────────────────────
Un `integer` de minutos y no un `interval`: nadie ofrece un servicio de 20
minutos y medio, y los minutos son directamente lo que pinta la pantalla y lo que
sumará el calendario. Un `interval` traería precisión de microsegundos para un
dato que en la práctica va de quince en quince.

Nullable porque solo un `servicio` la usa. Las 27 publicaciones de hoy —17
productos y 10 anuncios— no duran nada, y los eventos ya dicen cuánto duran con
`starts_at`/`ends_at`.

Que un servicio SÍ la necesite es regla del tipo y vive en `PostValidator`, igual
que la fecha del evento: la base no sabe qué es un servicio. Lo único que la base
afirma es que una duración, si está, sea positiva — cero minutos no es un
servicio corto, es un dato roto.

Revision ID: 0044_2026_08_16
Revises: 0043_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0044_2026_08_16"
down_revision: str | None = "0043_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSTS = "posts"
_DURATION = "duration_minutes"
_POSITIVE = "posts_duration_is_positive"


def upgrade() -> None:
    op.add_column(_POSTS, sa.Column(_DURATION, sa.Integer(), nullable=True))

    op.create_check_constraint(
        _POSITIVE,
        _POSTS,
        f"{_DURATION} IS NULL OR {_DURATION} > 0",
    )


def downgrade() -> None:
    op.drop_constraint(_POSITIVE, _POSTS, type_="check")
    op.drop_column(_POSTS, _DURATION)
