"""El ancla y la version minima de cada practica

Slice 2d de comida-justa: docs/features/wellbeing/027-2026-09-04-base-de-datos-de-practicas.md

LO QUE FALTABA PARA QUE UNA PRACTICA SEA UN HABITO
───────────────────────────────────────────────────────────────────────────────
Las 45 prácticas sembradas tienen el QUÉ (`title`), el PORQUÉ (`summary`, más los
estudios que lo sostienen) y el CÓMO (`how_to`). Les falta el CUÁNDO.

De las cuatro leyes que este producto se comprometió a seguir —están escritas en
`docs/features/wellbeing/003-2026-08-11-retos-atomicos.md` y llevadas a la
interfaz de los cuatro rituales—, el catálogo sólo cumplía media:

    Hacerlo obvio          5 de 45 decían el momento del día. Ésta es la columna.
    Hacerlo atractivo      la identidad la pone el pilar, no la práctica.
    Hacerlo fácil          `effort_minutes` en 12 de 45; falta la versión mínima.
    Hacerlo satisfactorio  es seguimiento, y eso es `user_practices`, más adelante.

«Penumbra total» es un buen consejo. No es un hábito hasta que dice cuándo.

`cue`: LA INTENCION DE IMPLEMENTACION
───────────────────────────────────────────────────────────────────────────────
Cuándo y dónde, en una frase: «Al apagar la computadora», «En la primera hora tras
despertar». Es lo que la literatura llama intención de implementación, y lo que
los cuatro rituales ya hacen con sus dos anclas.

Va traducido y no como una hora fija: la luz disponible cambia con el lugar y la
temporada, y ese fue justamente el argumento por el que el primer ritual se negó a
fijar «tomar el sol a las 6 p. m.». Un ancla es un momento de la vida de alguien,
no una hora del reloj.

`minimum`: LA VERSION QUE CUENTA
───────────────────────────────────────────────────────────────────────────────
Qué basta para que la repetición cuente. Nulo cuando la práctica ya es mínima —una
infusión o un libro en la mesita no tienen una versión más pequeña— y escrito
cuando la práctica es compuesta.

Nulo NO significa «no tiene mínimo»: significa que la práctica entera ya lo es.

POR QUE NO HAY COLUMNA `identity`
───────────────────────────────────────────────────────────────────────────────
Porque la identidad es del pilar, no de la práctica. «Soy una persona que respeta
los ritmos naturales de su cuerpo» vale igual para atenuar la casa que para la
descarga mental, y las cuatro frases ya existen y ya están traducidas.

Una columna por práctica habría pedido escribir 45 identidades donde hay 4
verdaderas, y noventa filas de texto para repetir la misma frase.

Revision ID: 0051_2026_09_05
Revises: 0050_2026_09_04
Create Date: 2026-09-05

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0051_2026_09_05"
down_revision: str | None = "0050_2026_09_04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TRANSLATIONS = "practice_translations"


def upgrade() -> None:
    # Nulas y sin `server_default`: una práctica sin ancla escrita todavía no
    # tiene ancla, y una cadena vacía por omisión sería indistinguible de una
    # escrita a medias. Es la misma forma que `how_to` y `safety_note`.
    op.add_column(_TRANSLATIONS, sa.Column("cue", sa.Text(), nullable=True))
    op.add_column(_TRANSLATIONS, sa.Column("minimum", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column(_TRANSLATIONS, "minimum")
    op.drop_column(_TRANSLATIONS, "cue")
