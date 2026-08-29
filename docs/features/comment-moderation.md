# Moderación de comentarios — esquema

> **Estado: slice 1 escrito, sin aplicar.** La migración `0047_2026-08-29_add_comment_moderation`
> está en el repositorio; `alembic upgrade head` contra la base compartida **no se ha corrido** y
> necesita aprobación explícita.

## Contexto

- **Problem:** un comentario no tiene moderación de ninguna clase. Ni se revisa, ni se puede
  denunciar, ni se puede bajar — quitarlo de la vista significa entrar a la base a mano, porque no
  existe columna que diga «esto no se enseña» y por tanto tampoco existe pantalla que lo haga. Las
  publicaciones sí lo tienen desde `0040`/`0041`.
- **Savings:** elimina el trabajo manual sobre una base que comparten tres repositorios, y le da
  salida a quien recibe el insulto, que hoy no tiene ninguna.
- **Why:** un comentario es lo que alguien escribe **sobre** el trabajo de otra persona. Un insulto
  bajo el producto de una vendedora hace más daño que una publicación mala: ella no lo escribió y
  no puede quitarlo.

## Por qué este repositorio, si el comentario es del sitio

La base es compartida y **Alembic es la única fuente de verdad del esquema**. El sitio
(`comida-justa`, Next.js) mantiene un espejo Drizzle de consulta y tipos, que no crea nada. Es la
misma razón por la que `0040` y `0041` viven aquí aunque `posts` y `post_reports` los use sobre todo
el sitio.

Este backend **no modela `comments`** —no hay `app/infrastructure/db/models/comment.py`— así que
`--autogenerate` no produce nada y la migración va escrita a mano, igual que aquellas dos.

## Lo que ya existe alrededor, para no repetirlo

En `comida-justa` se cerró antes lo que **no** es moderación (ver `docs/features/platform/030` y
`031` de ese repositorio):

| Ya resuelto | Qué dice |
| --- | --- |
| Quién firma | El autor sale de `auth()`, no de un parámetro del navegador |
| Cuánto cabe | 500 caracteres, comprobados en el servidor |
| Cómo se guarda | NFC, sin bidireccionales, sin invisibles, sin avalanchas de saltos |
| Cuántos por minuto | Cinco por persona, contados contra la base |

Ninguna de las cuatro mira **qué** se dice. Ese es el hueco que abre este slice.

## Slice 1 — El esquema (este)

Una sola migración, encadenada desde `0046_2026_08_18`:

| Objeto | Definición | Por qué |
| --- | --- | --- |
| `comments.moderation_status` | `text NOT NULL DEFAULT 'published'` + CHECK `(published, in_review, rejected)` | El `server_default` es lo que hace que aplicarla no cambie nada: los 45 comentarios de hoy siguen visibles y quien inserte sin conocer la columna sigue igual |
| `comments.moderation_reason` | `text NULL`, **sin** CHECK | La lista de motivos se moverá conforme se vea qué intenta colarse; la de estados no. Lo que cambia vive en la app |
| `comments.moderation_reviewed_at` | `timestamptz NULL` | Nulo en todo lo anterior: no se sabe, y `now()` sería inventar que se revisaron hoy |
| `ix_comments_moderation_pending` | Índice **parcial** sobre `<> 'published'` | Sirve al panel (poquísimas filas); el hilo pide `= 'published'` y no se beneficiaría de ningún índice |
| `comment_reports` | `id uuid`, `comment_id text → comments.id CASCADE`, `user_id text → users.id CASCADE`, `reason text NOT NULL`, `created_at`, `UNIQUE(comment_id, user_id)` | Calcada de `post_reports`. El UNIQUE es lo que hace que «5 denuncias» signifique cinco personas |
| `ix_comment_reports_comment_id` | Índice | La lectura del panel: cuántas denuncias tiene cada comentario |

### Criterios de aceptación

1. `alembic heads` devuelve **una sola** cabeza: `0047_2026_08_29`.
2. `upgrade()` es aditiva: ninguna fila existente cambia de significado y ningún `INSERT` que hoy
   funcione deja de funcionar.
3. `downgrade()` deshace exactamente lo que `upgrade()` creó, y en orden inverso.
4. Ningún modelo SQLAlchemy cambia, así que `alembic check` no debe reportar deriva.

### Sin `.feature` ni tests de comportamiento, y por qué

En este repositorio **no hay comportamiento nuevo**: nada lee ni escribe `comments`. El
comportamiento —revisar, denunciar, bajar, la cola del panel— vive entero en `comida-justa`.
Escribir escenarios aquí describiría a un actor que no existe.

## Slices siguientes (en `comida-justa`, no aquí)

2. **Espejo Drizzle** a mano en `src/infra/dataAccess/db/schema/`, para que los tipos conozcan las
   columnas nuevas. Sólo tiene sentido **después** de aplicar la migración.
3. **Revisar el comentario al escribirlo**, con `after()` y el clasificador que ya existe, igual que
   al publicar.
4. **Denunciar** desde la ficha, reutilizando la forma de `ReportPostUseCase`.
5. **La cola** en `/admin/moderacion`, que hoy sólo lista publicaciones.

## Pendiente de decisión

- **`alembic upgrade head` contra la base compartida.** No se ha corrido. Es una parada obligatoria
  en los dos repositorios.
- **Si la denuncia la puede hacer cualquiera o sólo quien tenga sesión.** La tabla asume sesión
  (`user_id NOT NULL`), que es lo que permite contar personas en vez de clics. Cambiarlo después
  costaría otra migración.
