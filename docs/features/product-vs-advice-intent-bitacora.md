# Bitácora — Separar consejo de búsqueda de producto por intención

## Slice 3 — 2026-09-18: `seeks_product` explícito + botón de confirmación en Telegram

**Objetivo:** dos problemas reales encontrados probando el bot desplegado (ver hallazgos de
2026-09-18 abajo, en la sección del fallback):

1. Mensajes de producto muy parecidos a los que sí acertaban ("no tienes nada con huevo?" →
   `Find product or service`, 1.0) seguían cayendo del lado del pilar ("Quiero comer algo con
   huevos, tienes algo?" → `Natural and nutritious food`, 0.98/0.99) — confirmado con datos reales
   de `ai_training_logs`. El ajuste de prompt del slice 1 (reforzar cuándo usar
   `Find product or service`) no bastó: un solo campo `intent` no puede representar dos preguntas
   distintas a la vez («de qué pilar habla» y «quiere comprar o quiere consejo»).
2. El usuario pidió de vuelta el botón "Sí" en Telegram para la pregunta de cierre (antes solo
   se podía contestar escribiendo "sí").

**Decisiones y razonamiento:**

- **`seeks_product: bool` como señal aparte del `intent`.** En vez de seguir puliendo cuándo el
  LLM elige `Find product or service` vs. un pilar, se le pide que conteste las dos preguntas por
  separado: `intent` sigue siendo el pilar/categoría (para elegir la práctica), y `seeks_product`
  dice si además pide un artículo concreto. `orchestrator.py` ahora entra a la rama de producto si
  `intent == Find product or service` **o** `seeks_product` es verdadero — el pilar deja de decidir
  por sí solo. `IntentResult.seeks_product` tiene default `False` para no romper `StubIntentResolver`
  ni tests existentes que no lo pasan.
- **Heurística de longitud/forma, agregada a pedido del usuario.** Un mensaje corto tipo
  buscador ("huevos", "pollo", "proteína", "ejercicio", "dormir") señala que quiere encontrar algo;
  una pregunta completa de cómo/qué ("¿Cómo mejorar mi sueño?", "¿Qué puedo comer para adelgazar?")
  señala que quiere guía, aunque hable del mismo pilar. Se agregó a los dos prompts como regla
  explícita, no solo como ejemplos sueltos — es más generalizable que enumerar frases.
- **Botón de confirmación (`confirm_advice_search`), solo Telegram.** Sigue el mismo patrón que ya
  usa el botón de "más opciones": `session.py` resuelve el intent a `Confirmation` **sin llamar al
  LLM** cuando `callback_data == "confirm_advice_search"` (ahorra una llamada y es determinista,
  igual que "más opciones"). `MessageResponder.send_advice_confirmation_button` lo manda justo
  después del mensaje de consejo, condicionado a `channel == TELEGRAM` — mismo criterio que ya usa
  el botón de más opciones para no ofrecerlo en WhatsApp. La rama de `Confirmation` sin oferta
  pendiente ahora usa un texto de respaldo (`response_text or "No tengo un consejo pendiente..."`)
  porque, al venir del botón, `response_text` puede venir vacío.

**Áreas tocadas:** `app/domain/models/intent.py` (campo nuevo), `app/infrastructure/clients/gemini.py`
(parseo), `app/infrastructure/clients/prompts/{telegram,hazlo_sano}.py` (instrucciones),
`app/use_cases/messages/{orchestrator,response,session}.py`, tests en `tests/test_ai_logging.py` y
`tests/unit/test_message_use_cases.py`.

**Comandos y resultados:** `uv run pytest -q` → 161 passed (incluye recapturar el golden de nuevo:
el usuario editó el título del Omelet para incluir "Huevos", lo que cambió su embedding y volvió a
desfasar `tests/golden/search_golden.json` — mismo mecanismo ya documentado, no es un bug nuevo).
`ruff check`/`format --check` limpios.

**Pendiente / riesgos no verificados:** igual que el ajuste de prompt del slice 1, `seeks_product`
no tiene cobertura automatizada de qué tan bien lo sigue el LLM en producción — solo se puede
validar observando `ai_training_logs`. La heurística de longitud es una instrucción, no una regla
determinista; un mensaje ambiguo de longitud media puede seguir fallando.

## Slice 1 — 2026-09-17

**Objetivo:** que el bot no antepusiera consejo+estudio (en dos mensajes) a un pedido claro de
producto, y que un pedido de consejo no disparara la búsqueda automática de productos en el mismo
turno.

**Decisiones y razonamiento:**

- Se reutilizó el intent existente `Find product or service` como la señal de "quiere un
  producto/artículo concreto", en vez de introducir un campo nuevo en `IntentResult`. Es el
  intent que el prompt ya define para este propósito; el problema real era que el LLM no siempre
  lo elegía frente a un pilar (p.ej. "quiero miel" → `Natural and nutritious food`). Se ajustó el
  texto de ambos prompts (`telegram.py`, `hazlo_sano.py`) para forzar esa elección.
- Se creó `compose_advice_message()` en `practices.py`: junta `response_text` (el consejo del LLM)
  y `format_practice()` (la práctica + su estudio) en un solo string, con una pregunta de cierre
  fija (`_ASK_ABOUT_PRODUCTS`) sobre si quiere ver productos/servicios cercanos. Es determinista
  (no depende del LLM) para que sea testeable y consistente.
- `orchestrator.py` se reestructuró: la decisión de qué enviar ahora es una rama de tres caminos
  (`seeks_product` / `is_relevant` pilar / resto) en vez de "enviar `response_text` siempre + tal
  vez práctica + siempre buscar productos". Para el camino de pilar, ya no se llama a
  `self.searcher.search_and_update_session` — el catálogo queda pendiente del slice 2.

**Áreas tocadas:**

- `app/use_cases/messages/orchestrator.py` — composición de la respuesta por intención.
- `app/use_cases/messages/practices.py` — `compose_advice_message()`.
- `app/infrastructure/clients/prompts/telegram.py`, `hazlo_sano.py` — instrucción reforzada para
  `Find product or service` (ajuste de prompt, no determinista).
- Tests: `tests/unit/test_message_use_cases.py`, `tests/unit/test_practice_advisor.py`,
  `tests/unit/test_ai_intent.py` (este último tenía una aserción que codificaba el comportamiento
  viejo — se actualizó a la nueva composición).

**Comandos y resultados:**

- `uv run pytest -q` → 145 passed, 3 deselected en el momento del slice (sin `DATABASE_URL`
  alcanzable desde este entorno). Actualizado 2026-09-17 tras conectar la base (ver nota abajo):
  152 passed, 1 failed — el failure es preexistente en `main`, ver bitácora general.
- `uv run ruff check` / `uv run ruff format --check` sobre los archivos tocados → limpios. El
  `ruff check`/`format --check` global preexistente ya reportaba issues en archivos de migraciones
  Alembic no relacionados (`Union[...]` sin actualizar, formateo pendiente); no se tocaron.

**Desviaciones del roadmap:** ninguna.

**Pendiente / riesgos no verificados:**

- El ajuste de prompt (qué intent elige el LLM) no tiene cobertura automatizada — solo se puede
  validar observando `ai_training_log` en producción o con pruebas manuales contra Gemini real.
- `uv run alembic check` no se ejecutó: este slice no tocó modelos de persistencia.
- No se hizo smoke test local (`uvicorn --reload`) porque el cambio es de lógica pura de
  orquestación, cubierto por los tests unitarios; no hay UI que probar.

## Slice 2 — 2026-09-17

**Objetivo:** que un "sí" del usuario después del mensaje de consejo dispare la búsqueda de
productos de ese pilar, sin que tenga que repetir la consulta original.

**Decisiones y razonamiento:**

- Se reutilizó `product_recommendations` (vía `RecommendationRepository`, ya existente) como
  marcador de "oferta pendiente": al enviar el mensaje de consejo, se crea una fila con el pilar
  (`intent`), la consulta original (`query=msg.text`) y `product_ids=[]`. Es el mismo mecanismo que
  ya usa el bot para la sesión de "más opciones" — no se tocó el esquema ni se añadió tabla nueva.
- `product_ids` vacío es la señal de "consejo ofrecido, catálogo todavía no buscado"; una vez que
  `search_and_update_session` encuentra productos, `add_product_ids` deja de estar vacía y esa
  misma fila ya no calificaría como oferta pendiente si se volviera a preguntar.
- Se añadió `_pending_advice_offer()` en `orchestrator.py`: busca la última recomendación del
  usuario y la descarta si no es de un pilar, si ya tiene productos, o si pasó la ventana de 1 hora
  (misma ventana que ya usa la reutilización de sesión en `session.py`, por consistencia).
- Cuando el intent resuelto es `Confirmation`: si hay oferta pendiente, se busca con
  `pending_offer.query` e `pending_offer.intent` (no con el texto "sí"/"claro" del usuario, que no
  sirve como consulta semántica) y se responde con productos o el fallback. Si no hay oferta
  pendiente, el comportamiento es idéntico al de antes: se envía el `response_text` del LLM.
- Nota de rendimiento aceptada conscientemente: `get_last_by_user` se llama dos veces en el camino
  de `Confirmation` (una dentro de `SessionResolver.resolve`, otra en `_pending_advice_offer`)
  porque `SessionResolver` no expone `last_rec` en su contrato de retorno. Cambiar ese contrato
  para ahorrar una consulta quedó fuera de alcance de este slice — es una optimización, no una
  corrección de comportamiento.

**Áreas tocadas:**

- `app/use_cases/messages/orchestrator.py` — persistencia de la oferta pendiente y rama de
  `Confirmation`.
- Tests: `tests/unit/test_message_use_cases.py` (6 casos nuevos: camino feliz, sin coincidencias,
  sin oferta, oferta ya consumida, oferta vieja, y que el turno de consejo persiste la marca).
- `docs/features/product-vs-advice-intent.md` y `features/product_vs_advice_intent.feature`:
  slice 2 pasó de `@future` (coarse) a `@slice-2` con criterios de aceptación concretos.

**Comandos y resultados:**

- `uv run pytest -q` → 153 passed, 1 failed (mismo failure preexistente de `test_search_golden.py`,
  ver nota siguiente).
- `uv run ruff check` / `uv run ruff format --check` sobre los archivos tocados → limpios.

**Nota post-slice 2 (2026-09-17): validación de conexión a la base compartida.** El usuario
actualizó las variables de entorno (`.env`) para que la base de datos compartida (Supabase) sea
alcanzable desde este entorno. Se re-ejecutó `uv run pytest -q`:

- `test_publications_from_the_website_now_compete_in_the_pool` y
  `test_a_publication_without_seller_can_still_be_recommended` ahora **pasan** (antes se saltaban
  por falta de conexión).
- `test_candidate_pool_matches_the_pre_migration_golden` **sigue fallando**, pero no por este
  feature: falla igual en `main` sin ninguno de estos cambios (verificado con `git stash`). Es un
  desfase entre `tests/golden/search_golden.json` y el orden real que hoy devuelve
  `search_posts_semantic()` — dos productos con distancia coseno casi idéntica
  (`4e256323-9965-5f82-a8d6-6fc2849e9c77` y `6fc8a463-8a49-5004-bb98-6f60e46d01f2`) intercambiaron
  posición en la consulta `d70c8ffc-344e-514c-b052-3d1e0cf112fb`. Es deriva de datos/ranking en la
  base compartida (o el golden quedó desactualizado), no un bug de código introducido aquí — no se
  tocó ni la función SQL ni el golden. Queda fuera del alcance de esta feature; se reporta como
  hallazgo separado.
- Estado final de la suite completa en ese momento: **153 passed, 1 failed** (ese failure
  preexistente).

## Hallazgo separado — desfase del golden de búsqueda (2026-09-17, investigado a pedido del usuario)

**No es parte de esta feature.** Se documenta aquí porque se descubrió y se resolvió durante la
validación de este trabajo, pero es un problema de infraestructura de tests preexistente y ajeno
al consejo/producto. Se recomienda commitear por separado si se hace un PR de esta feature.

**Investigación (todo de solo lectura contra la base compartida):**

- La distancia coseno que el golden guardaba para `6fc8a463...` ("Electrolitos de frutos rojos")
  frente a la consulta `d70c8ffc...` ("Agua de piña con pepino") era `0.223040695`; la distancia
  real, recalculada directamente con el operador `<=>` (sin pasar por `search_posts_semantic()`,
  para descartar aproximación del índice HNSW), es `0.23383096711777873` — un cambio real de
  ~0.0108, no ruido de punto flotante. El otro producto implicado no cambió. Conclusión: el
  *embedding* de ese producto se actualizó legítimamente después de capturarse el golden (edición
  de contenido o re-embedding); `post_translations` no tiene `updated_at` para precisar cuándo.
- Al intentar recapturar con `scripts/capture_search_golden.py` se encontró que la tabla legacy
  `products` (fuente original del golden) **ya no existe** en la base — se dio de baja después de
  la migración de catálogo unificado. El script, tal como estaba, habría fallado.

**Decisiones (aprobadas por el usuario en cada paso):**

1. Reescribir `scripts/capture_search_golden.py` para que use `posts`/`post_translations`
   (la misma función `search_posts_semantic()` que ya consume el bot) como única fuente, tanto
   para capturar como para `--verify`. El propósito del golden cambia de "demostrar que la
   migración de julio no alteró el ranking" (ya probado, tabla origen ya no existe) a "detectar
   regresiones futuras del ranking sobre las mismas 9 consultas ya trackeadas". Las consultas
   trackeadas se preservan tal cual (se leen del golden existente, no se recalculan desde cero).
2. Recapturar `tests/golden/search_golden.json` con el script nuevo.
3. Al verificar, apareció un **segundo fallo, distinto**, en una consulta diferente
   (`8aedb15d...`). Se investigó y resultó ser un bug latente en
   `test_candidate_pool_matches_the_pre_migration_golden`: filtraba el pool ancho (4×) de CADA
   consulta contra la unión global de ids de las 9 consultas del golden, en vez de contra los ids
   de esa misma consulta. Con el catálogo actual, un producto trackeado únicamente por la consulta
   `d70c8ffc...` (`891e921f...`) también aparece —legítimamente, por cercanía semántica real—
   dentro del pool ancho de `8aedb15d...`, y el filtro global lo colaba en la comparación de una
   consulta que nunca lo esperaba. Se corrigió el filtro para que sea por consulta
   (`expected_ids = {row["id"] for row in expected_rows}` dentro del loop, no fuera). La otra
   prueba del archivo que sí necesita el conjunto global (`test_publications_from_the_website_...`,
   que verifica que posts *nuevos*, ajenos a las 9 consultas, entren a competir) no se tocó — su
   uso del conjunto global es intencional y correcto.
4. Se actualizó el docstring de `tests/test_search_golden.py` para reflejar la nueva fuente y la
   semántica corregida del filtro.

**Comandos y resultados:**

- `uv run python scripts/capture_search_golden.py` → golden guardado (9 consultas, 180 filas).
- `uv run python scripts/capture_search_golden.py --verify` → OK.
- `uv run pytest tests/test_search_golden.py -v` → 3 passed.
- `uv run pytest -q` (suite completa) → **154 passed, 0 failed.**
- `uv run ruff check` / `uv run ruff format --check` sobre los archivos tocados → limpios.

**Áreas tocadas:** `scripts/capture_search_golden.py`, `tests/golden/search_golden.json`,
`tests/test_search_golden.py`. Nada de esto pertenece a `app/`; no afecta el comportamiento del
bot.

**Pendiente / riesgos no verificados:**

- No hay forma de confirmar, sin `updated_at` en `post_translations`, exactamente cuándo o por qué
  cambió el embedding de "Electrolitos de frutos rojos". Si el equipo de datos tiene un pipeline de
  re-embedding, podría valer la pena agregar esa columna para poder auditar esto en el futuro.
- No se investigó si hay OTROS golds o pruebas similares en el repo con el mismo patrón de filtro
  global-vs-por-consulta que podrían tener el mismo bug latente.

**Desviaciones del roadmap:** ninguna.

**Pendiente / riesgos no verificados:**

- Igual que en slice 1: el ajuste de prompt no tiene cobertura automatizada.
- No se verificó contra una base de datos real (`uv run alembic check` no aplica: no hay cambios de
  modelos) ni con Gemini real que un "sí" textual efectivamente resuelva a `Confirmation` — la regla
  ya estaba en el prompt antes de este cambio, no se modificó.
- La ventana de 1 hora es la misma que ya usaba el código para "más opciones"; no se validó con
  datos reales si es el valor correcto para este caso de uso (podría ser demasiado larga o corta).

## Hallazgo separado — el fallback "no encontré productos" no se persistía (2026-09-18)

**Tampoco es parte de esta feature**, pero se descubrió validando el flujo real en el bot
desplegado (el usuario probó "Miel"/"Huevo?" en Telegram) y se documenta/corrige aquí.

**Cómo se descubrió:** se revisó `messages` y `ai_training_logs` (solo lectura) para el
intercambio real "Huevo?" → consejo combinado (correcto, tal como diseña el slice 1) → "Si" →
`Confirmation`. El flujo de slice 2 buscó productos para "huevo" y no encontró ninguno dentro del
umbral (`0.35`); el más cercano, "Omelet con ensalada", quedó en distancia `0.389` — confirmado
recalculando el embedding real contra la base. Es una limitación de catálogo/umbral, no un bug.

Pero la respuesta de fallback ("No encontré productos...") **no aparecía en `messages`** aunque sí
le había llegado al usuario por Telegram. Causa: `MessageResponder.send_fallback_no_products`
(preexistente, no tocado por los slices 1/2) llamaba a `messaging_service.send_message(...)`
directo, sin pasar por `self.send_message(...)` — el único método que también persiste en
`message_repo`. Todas las demás respuestas (`send_message`, `send_practice`, `send_products`) sí
persisten.

**Fix:** `send_fallback_no_products` ahora recibe `user` y delega en `self.send_message(...)`.
Se actualizaron los dos call sites en `orchestrator.py` (rama de producto sin resultados, rama de
`Confirmation` sin resultados) para pasar `user`.

**Comandos y resultados:** `uv run pytest -q` → 154 passed. `ruff check`/`format --check` limpios.

**Áreas tocadas:** `app/use_cases/messages/response.py`, `app/use_cases/messages/orchestrator.py`,
`tests/unit/test_message_use_cases.py` (nueva aserción de persistencia en el test de fallback sin
coincidencias).

## Recap

Slices 1 y 2 completos y en verde: los pedidos de producto van solo con productos; los pedidos de
consejo van en un único mensaje con el estudio y terminan preguntando por productos cercanos; y un
"sí" a esa pregunta busca y envía los productos de ese pilar sin que la persona repita la consulta.

## Próximos pasos (opciones)

1. Validar en logs reales (`ai_training_log`) que el ajuste de prompt efectivamente mueve mensajes
   tipo "quiero miel" hacia `Find product or service` y no hacia el pilar, y que un "sí" suelto
   resuelve a `Confirmation` de forma consistente.
2. Si se confirma que el ajuste de prompt no basta, considerar una señal explícita adicional en el
   JSON de salida del LLM (p.ej. `seeks_product: bool`) en vez de depender solo del `intent`.
3. Si el doble `get_last_by_user` en el camino de `Confirmation` importa en producción, extender el
   contrato de `SessionResolver.resolve` para devolver `last_rec` y reutilizarlo.
