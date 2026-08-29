# Bitácora — Moderación de comentarios

## Slice 1 — El esquema (2026-08-29)

### Objetivo

Dar a los comentarios el estado de moderación y la tabla de denuncias que las publicaciones tienen
desde `0040`/`0041`, para que dejen de ser el único contenido del sitio que sólo se puede bajar
entrando a la base a mano.

### Decisiones y por qué

1. **Calcada de la 0040 y la 0041, deliberadamente.** Mismos tres estados, mismo `server_default`,
   mismo criterio de CHECK —lo tiene el estado, no el motivo—, mismo índice parcial y misma forma de
   tabla de denuncias con su UNIQUE. Dos modelos de moderación en la misma base serían dos paneles,
   dos vocabularios y dos sitios donde arreglar el mismo fallo. Las razones ya argumentadas allí no
   se repiten en el docstring; sólo se documenta lo que cambia.

2. **`comment_reports.comment_id` es `text`, no `uuid`.** `comments.id` es `text` porque convive el
   id que venía de Firestore con el uuid de lo creado después, y una FK tiene que llevar el tipo de
   la columna a la que apunta. Su propio `id` sí nace `uuid`: no arrastra historia. Es exactamente
   lo que hizo la 0041 con `post_id`.

3. **`ON DELETE CASCADE` en las dos claves foráneas.** Una denuncia de un comentario borrado no
   significa nada y sólo inflaría cuentas. Y como `comments` ya cae en cascada desde `posts`, borrar
   una publicación se lleva sus comentarios y ahora también las denuncias de esos comentarios, en un
   paso y sin filas huérfanas.

4. **Escrita a mano, no con `--autogenerate`.** Este backend no modela `comments`: no hay
   `app/infrastructure/db/models/comment.py` porque ni la lee ni la escribe. `--autogenerate` no
   habría producido nada. Es el mismo caso de la 0040 y la 0041.

5. **Sin `.feature` ni tests de comportamiento, y dicho explícitamente.** Aquí no hay comportamiento
   nuevo. Revisar, denunciar, bajar y la cola del panel viven enteros en `comida-justa`. Escribir
   escenarios en este repositorio describiría a un actor que no existe.

6. **Se creó `docs/features/`, que no existía.** `AGENTS.md` pide el roadmap ahí, pero el
   repositorio no tenía carpeta `docs/`: la 0040 documentó su razonamiento dentro del propio
   docstring y apuntó al roadmap del repo `comida-justa`. Se hicieron **las dos cosas** —docstring
   largo, como manda la costumbre del repositorio, y el roadmap donde lo pide `AGENTS.md`— en vez de
   elegir una y dejar la otra a medias.

7. **No se revisa nada hacia atrás.** Los 45 comentarios quedan `published`. Pasarlos por el
   clasificador dentro de la migración se descartó por lo mismo que en la 0040: una migración que
   llama a una API externa no es reversible ni repetible.

### Ficheros tocados

- `alembic/versions/0047_2026-08-29_add_comment_moderation.py` (nuevo).
- `docs/features/comment-moderation.md` (nuevo, y con él la carpeta `docs/`).
- `docs/features/comment-moderation-bitacora.md` (este).

Ningún modelo, ningún caso de uso, ningún endpoint.

### Validación

Se montó el entorno local completo para poder hacerla de verdad (ver la sección siguiente).

| comprobación | resultado |
| --- | --- |
| `uv run ruff check` sobre la migración | **limpio** |
| `uv run ruff format --check` sobre la migración | **ya formateada** |
| `uv run pytest` | **128 pasan, 2 fallan** — las dos son `test_search_golden.py` |
| `uv run alembic upgrade head` contra Postgres 17 **local y vacío** | **las 47 migraciones aplican**, `0047` incluida |
| `uv run alembic current` | `0047_2026_08_29 (head)` |
| Esquema resultante, leído de `information_schema` y `pg_constraint` | las 3 columnas, el CHECK con los 3 estados, el índice **parcial** (`WHERE moderation_status <> 'published'`), la tabla `comment_reports`, su `UNIQUE(comment_id, user_id)` y su índice |
| `uv run alembic downgrade -1` y `upgrade head` otra vez | **reversible**: tras el ciclo vuelven a estar las 3 columnas, la tabla, los 2 índices y las 2 restricciones |

#### Los 2 tests que fallan no son de esta migración

`test_search_golden.py` consulta datos reales —cuenta productos sin `embedding` y arma un pool de
candidatos— y la base local está **vacía**: `posts=0`, `comments=0`. Fallan por falta de datos
sembrados, no por el esquema. Antes de montar el entorno fallaban tres; con una base alcanzable pasa
una más.

#### `alembic check` no sirve en este repositorio, y conviene saber por qué

Reporta deriva masiva: propone **borrar `posts`, `accounts`, `customer_orders`, `post_translations`**
y el resto de tablas del sitio. No es culpa de esta migración —`posts` existe desde mucho antes— sino
de que los modelos SQLAlchemy de este backend cubren sólo el subconjunto del bot, mientras la base
tiene las 26 tablas.

Es exactamente la razón por la que las migraciones de tablas del sitio se escriben a mano: un
`--autogenerate` en este repositorio propondría **dropear medio esquema**. Queda anotado aquí porque
el `AGENTS.md` lista `alembic check` entre las validaciones por defecto y alguien va a correrlo.

### El entorno local, que no existía

> Esto describe **la máquina concreta donde se escribió la migración**, que partía de cero. Si vas a
> trabajar en otra que ya tenga el entorno montado, salta a la tabla de trampas: las tres pueden
> aparecer igual, o ninguna.

Nada de lo anterior se podía correr al empezar: no había `uv`, ni Python 3.12, ni `.venv`. Lo que se
instaló y por qué:

| paso | decisión |
| --- | --- |
| `winget install astral-sh.uv` | uv 0.12.7 |
| `uv python install 3.12` | **uv gestiona su propio Python 3.12.14**; el 3.11.6 del sistema no se tocó, que puede estar sirviendo a otros proyectos |
| `uv sync` | entorno reproducido desde `uv.lock` |
| `.env` local (ignorado por git) | credenciales externas **falsas** a propósito; los tests traen las suyas en `TestSettings`, y sólo hacen falta aquí porque `Settings()` se construye al importar la app |
| Docker Desktop + `docker compose up -d db` | Postgres 17 local, para no acercarse a la base compartida |

Tres trampas que costaron tiempo y quedan documentadas en el propio `.env`:

1. **Las `POSTGRES_*` no pueden vivir en `.env`.** `Settings` prohíbe claves extra y ese fichero lo
   lee pydantic. Van por `docker compose --env-file .env.database`.
2. **El contenedor va al puerto 5433, no al 5432.** Esta máquina tiene un **PostgreSQL 16 nativo de
   Windows** como servicio, escuchando en `0.0.0.0:5432`; el proxy de Docker se queda en IPv6 y
   `localhost` resuelve antes al nativo, que tiene otras credenciales. El síntoma es un
   `connection was closed in the middle of operation` que parece de red y es de autenticación. Se
   movió el contenedor en vez de parar el servicio.
3. **La imagen `postgres:17` del compose no trae las extensiones que el esquema necesita**
   (`postgis` y `vector`; `btree_gist` sí viene). Se instalaron dentro del contenedor con `apt`.
   **Eso se pierde al recrearlo** — ver Próximos pasos.

Comandos para reproducirlo:

```
$env:POSTGRES_PORT="5433"; docker compose --env-file .env.database up -d db
docker compose --env-file .env.database exec -u root db sh -c "apt-get update && apt-get install -y postgresql-17-postgis-3 postgresql-17-pgvector"
uv run alembic upgrade head
```

### Recap

La migración `0047` está escrita, encadenada desde el head, y **probada de verdad**: aplica sobre un
Postgres 17 local desde cero, produce exactamente el esquema especificado y se deshace sin residuos.
**La base compartida sigue intacta** — no se corrió nada contra ella. La rama es
`feat/comment-moderation-schema` y **no hay commit**: el `AGENTS.md` de este repositorio prohíbe
commitear sin que se pida. El esquema es aditivo: aplicarla no cambia ninguna fila existente ni rompe
ningún `INSERT` que hoy funcione.

De paso quedó montado el entorno local que no existía, con sus tres trampas documentadas.

### Próximos pasos (opciones)

1. **Aplicarla a la base compartida.** Es lo único que falta de este slice y necesita aprobación
   explícita. Se puede revisar antes con `uv run alembic upgrade head --sql`.
2. **Arreglar la imagen del compose.** `postgres:17` no trae `postgis` ni `vector`, así que hoy
   `alembic upgrade head` **no funciona en local recién clonado** sin instalar paquetes a mano. Es
   un defecto real del entorno de desarrollo, no una molestia mía: cualquiera que clone se topa con
   lo mismo. Merece su propio slice —elegir imagen o añadir un paso de build— y no se hizo aquí para
   no mezclarlo con el esquema.
3. **Seguir en `comida-justa`** con el comportamiento: espejo Drizzle, revisión al escribir con
   `after()`, denuncia desde la ficha, y la cola del panel que hoy sólo lista publicaciones.
4. **Decidir si la denuncia exige sesión.** La tabla lo asume (`user_id NOT NULL`), que es lo que
   permite contar personas en vez de clics; cambiarlo después costaría otra migración.

**Pendiente de tu parte:** decidir cuándo se aplica a la base compartida, y si quieres commit en esta
rama — hoy los dos ficheros están sin versionar.
