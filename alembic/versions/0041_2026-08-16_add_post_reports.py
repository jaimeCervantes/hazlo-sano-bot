"""Denuncias de la comunidad sobre una publicación

Slice 3 de docs/features/filtro-al-publicar.md (repo comida-justa).

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
El clasificador del slice 2 acierta con lo evidente —midiendo contra el catálogo
real: 27 de 27 aceptadas, 6 de 6 basuras rechazadas— pero es un modelo, no un
oráculo. Lo que deje pasar hoy no lo ve nadie: el admin tendría que toparse con
ello navegando, y nadie navega su propio catálogo buscando problemas.

Quien sí se topa es la comunidad, que lo lee todos los días. Esta tabla es el
canal para que avise.

UNA DENUNCIA AVISA, NO OCULTA
───────────────────────────────────────────────────────────────────────────────
La versión que se descartó era la del roadmap: que una denuncia mandara la
publicación a `in_review`, o sea que la ocultara. Eso convierte el botón en un
arma: cualquiera podría vaciar el catálogo denunciando una publicación tras otra,
y el sitio no tendría cómo impedirlo.

El daño no es simétrico. Una denuncia falsa que oculta le quita la venta a un
vendedor real EN EL ACTO; una denuncia legítima esperando a que el admin la mire
cuesta unas horas de una publicación mala arriba — y esa publicación ya pasó por
el clasificador, así que no es de las evidentes.

Así que la publicación NO cambia de estado al ser denunciada. Sigue publicada, y
lo que cambia es que aparece en el panel con su cuenta. Decide una persona.

Por eso esto es una tabla y no una columna: hay que saber CUÁNTAS y DE QUIÉN.
Una bandera `is_reported` no distingue una denuncia de doce, ni impide que la
misma persona la levante cien veces.

UNA POR PERSONA Y POR PUBLICACIÓN
───────────────────────────────────────────────────────────────────────────────
`UNIQUE(post_id, user_id)` es lo que hace que la cuenta signifique algo. Sin él,
"5 denuncias" podría ser una persona pulsando cinco veces, y el número que el
admin usa para priorizar sería ruido.

Es también la razón por la que denunciar exige sesión: sin identidad no hay a qué
aplicarle el UNIQUE. El costo está aceptado y es real — alguien que ve algo grave
y no tiene cuenta no puede avisar.

`ON DELETE CASCADE` EN LAS DOS FKs
───────────────────────────────────────────────────────────────────────────────
Si se borra la publicación, sus denuncias no significan nada. Y si se borra la
cuenta, la denuncia pierde lo que la hacía contar: ser la voz de UNA persona.
Conservarla con `user_id` nulo inflaría la cuenta con votos que ya no se pueden
atribuir, y además rompería el UNIQUE (en Postgres varios NULL conviven en un
índice único), que es justo lo que sostiene el número.

EL MOTIVO ES LA MISMA LISTA CERRADA DEL CLASIFICADOR
───────────────────────────────────────────────────────────────────────────────
`off_topic`, `health_claim`, `spam`, `offensive`, `restricted_product`. Que quien
denuncia hable el mismo vocabulario que el clasificador y que el panel es lo que
permite leer las tres cosas juntas sin traducir nada.

Sin `CHECK`, por el mismo criterio que `posts.moderation_reason`: esa lista se va
a mover conforme se vea qué denuncia la gente de verdad, y la valida la app.

Revision ID: 0041_2026_08_16
Revises: 0040_2026_08_16
Create Date: 2026-08-16

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0041_2026_08_16"
down_revision: str | None = "0040_2026_08_16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REPORTS = "post_reports"
_ONE_PER_PERSON = "post_reports_one_per_person"
_BY_POST = "ix_post_reports_post_id"


def upgrade() -> None:
    op.create_table(
        _REPORTS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "post_id",
            sa.Text(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Quién avisó. NOT NULL: sin identidad no hay a qué aplicarle el UNIQUE,
        # y una denuncia anónima no se puede contar.
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Código de la app (`off_topic`, `spam`, …), nunca texto libre: lo que se
        # le enseña al admin sale del catálogo de i18n.
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Lo que hace que "5 denuncias" signifique cinco personas.
        sa.UniqueConstraint("post_id", "user_id", name=_ONE_PER_PERSON),
    )

    # La lectura del panel: cuántas denuncias tiene cada publicación.
    op.create_index(_BY_POST, _REPORTS, ["post_id"])


def downgrade() -> None:
    op.drop_index(_BY_POST, table_name=_REPORTS)
    op.drop_table(_REPORTS)
