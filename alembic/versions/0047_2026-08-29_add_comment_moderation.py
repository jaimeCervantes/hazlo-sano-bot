"""Estado de moderación y denuncias de los comentarios

Slice 1 de docs/features/comment-moderation.md.
Continúa en el repo comida-justa: docs/features/platform/030 y 031.

EL PROBLEMA
───────────────────────────────────────────────────────────────────────────────
Un comentario no tiene moderación de ninguna clase. Ni se revisa, ni se puede
denunciar, ni se puede bajar: quitarlo de la vista significa entrar a la base a
mano, porque no existe columna que diga «esto no se enseña» y por tanto tampoco
existe pantalla que lo haga.

Las publicaciones sí lo tienen desde la 0040 y la 0041. Los comentarios se
quedaron fuera, y son el sitio donde más duele: un comentario es lo que alguien
escribe **sobre** el trabajo de otra persona. Un insulto bajo el producto de una
vendedora hace más daño que una publicación mala, porque ella no lo escribió y
hoy no puede quitarlo.

Inventario del 2026-08-29: 45 comentarios. Ninguno ha habido que bajar todavía.
La columna llega antes de que haga falta, que es cuando sale barato — el mismo
razonamiento de la 0040 con sus 27 publicaciones.

LO QUE YA SE HIZO ANTES QUE ESTO, Y POR QUÉ NO BASTA
───────────────────────────────────────────────────────────────────────────────
En comida-justa, la acción que escribe un comentario dejó de aceptar al autor
como parámetro del navegador (antes se podía firmar con el id de otra persona),
se acotó el contenido a 500 caracteres, se normaliza el texto —bidireccionales,
invisibles, avalanchas de saltos— y hay un tope de cinco por minuto y persona.

Todo eso dice **quién** escribe, **cuánto** cabe y **cuántos** por minuto.
Ninguna dice **qué** se dice, y ese es el hueco que abre esta migración.

CALCADA DE LA 0040 Y LA 0041, A PROPÓSITO
───────────────────────────────────────────────────────────────────────────────
Mismos tres estados, mismo `server_default`, mismo criterio de CHECK, mismo
índice parcial, misma forma de tabla de denuncias con su UNIQUE. Dos modelos de
moderación distintos en la misma base serían dos paneles, dos vocabularios y dos
sitios donde arreglar el mismo fallo. Las decisiones que ya se argumentaron allí
no se repiten aquí; lo que sigue es sólo lo que cambia.

`comment_id` ES `text`, NO `uuid`
───────────────────────────────────────────────────────────────────────────────
`comments.id` es `text` porque convive el id que venía de Firestore
("j5FOSBacjlJrX9dRU2Hw") con el uuid de lo creado después. La FK tiene que
tener el tipo de la columna a la que apunta, así que `comment_reports.comment_id`
es `text` — al contrario que su propio `id`, que sí nace `uuid` porque no arrastra
historia. La 0041 hizo exactamente lo mismo con `post_id`.

EL `ON DELETE CASCADE` DE LAS DENUNCIAS
───────────────────────────────────────────────────────────────────────────────
Si se borra el comentario, sus denuncias no significan nada: apuntan a algo que
ya no está y sólo servirían para inflar cuentas. Y `comments` ya cae en cascada
desde `posts`, así que borrar una publicación se lleva sus comentarios y ahora
también las denuncias de esos comentarios, en un solo paso y sin filas huérfanas.

ESTA MIGRACIÓN NO REVISA NADA HACIA ATRÁS
───────────────────────────────────────────────────────────────────────────────
Los 45 comentarios de hoy quedan `published`. Pasarlos por el clasificador dentro
de la migración se descartó por lo mismo que en la 0040: una migración que llama
a una API externa no es reversible ni repetible. Repasarlos es un script aparte,
que se corre cuando el prompt esté afinado y cuyo resultado se mira antes de
escribirlo.

QUÉ NO TRAE
───────────────────────────────────────────────────────────────────────────────
No hay `moderated_by`: ser admin sigue siendo un correo en
`HAZLO_SANO_ADMIN_EMAILS`, no un rol en la base, así que una FK guardaría con
precisión algo que la aplicación todavía no modela. Y no hay modelo SQLAlchemy
para `comments` en este backend —no la lee ni la escribe—, de ahí que esta
migración vaya a mano y no por `--autogenerate`, igual que la 0040 y la 0041.

Revision ID: 0047_2026_08_29
Revises: 0046_2026_08_18
Create Date: 2026-08-29

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0047_2026_08_29"
down_revision: str | None = "0046_2026_08_18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMMENTS = "comments"
_STATUS = "moderation_status"
_REASON = "moderation_reason"
_REVIEWED_AT = "moderation_reviewed_at"

_STATUS_CHECK = "comments_moderation_status_allowed"
_PENDING_INDEX = "ix_comments_moderation_pending"

_ALLOWED_STATUSES = ("published", "in_review", "rejected")

_REPORTS = "comment_reports"
_ONE_PER_PERSON = "comment_reports_one_per_person"
_BY_COMMENT = "ix_comment_reports_comment_id"


def upgrade() -> None:
    op.add_column(
        _COMMENTS,
        sa.Column(
            _STATUS,
            sa.Text(),
            nullable=False,
            # Lo que hace que aplicar esto no cambie nada: los 45 comentarios de
            # hoy siguen visibles, y quien inserte sin conocer la columna sigue
            # igual. Al hilo le escribe el sitio; el bot ni lo lee.
            server_default=sa.text("'published'"),
        ),
    )

    # Nulo mientras no haya nada que explicar. Guarda un código de la app
    # (`off_topic`, `spam`, …), jamás el texto que redactó el modelo: lo que se
    # le enseña a la persona sale del catálogo de i18n.
    op.add_column(_COMMENTS, sa.Column(_REASON, sa.Text(), nullable=True))

    # Cuándo se fijó el estado actual. Nulo en todo lo anterior a esta migración:
    # no se sabe, y `now()` sería inventarse que se revisaron hoy.
    op.add_column(
        _COMMENTS,
        sa.Column(_REVIEWED_AT, sa.TIMESTAMP(timezone=True), nullable=True),
    )

    op.create_check_constraint(
        _STATUS_CHECK,
        _COMMENTS,
        sa.column(_STATUS).in_(_ALLOWED_STATUSES),
    )

    # Parcial a propósito: sirve al panel —lo no publicado, poquísimas filas— y
    # no al hilo de una ficha, que pide `= 'published'` y no se beneficiaría de
    # ningún índice porque casi todas las filas cumplen.
    op.create_index(
        _PENDING_INDEX,
        _COMMENTS,
        [_STATUS],
        postgresql_where=sa.text(f"{_STATUS} <> 'published'"),
    )

    op.create_table(
        _REPORTS,
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # `text` y no `uuid`: es el tipo de `comments.id`, que arrastra los ids
        # de Firestore. En cascada porque una denuncia de un comentario borrado
        # no significa nada y sólo inflaría cuentas.
        sa.Column(
            "comment_id",
            sa.Text(),
            sa.ForeignKey("comments.id", ondelete="CASCADE"),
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
        # Código de la app (`off_topic`, `spam`, …), nunca texto libre.
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Lo que hace que "5 denuncias" signifique cinco personas.
        sa.UniqueConstraint("comment_id", "user_id", name=_ONE_PER_PERSON),
    )

    # La lectura del panel: cuántas denuncias tiene cada comentario.
    op.create_index(_BY_COMMENT, _REPORTS, ["comment_id"])


def downgrade() -> None:
    op.drop_index(_BY_COMMENT, table_name=_REPORTS)
    op.drop_table(_REPORTS)
    op.drop_index(_PENDING_INDEX, table_name=_COMMENTS)
    op.drop_constraint(_STATUS_CHECK, _COMMENTS, type_="check")
    op.drop_column(_COMMENTS, _REVIEWED_AT)
    op.drop_column(_COMMENTS, _REASON)
    op.drop_column(_COMMENTS, _STATUS)
