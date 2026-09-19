# Bitácora — Catálogo a petición

## Slice 1 — La oferta sustituye al volcado (2026-09-16)

### Objetivo

Que una consulta de los cuatro pilares deje de terminar en un volcado de fichas de producto que
nadie pidió, y que el consejo deje de cerrarse con una pregunta de compromiso —«¿a qué hora vas a
correr?»— a la que este bot no puede dar seguimiento porque no guarda nada de lo que le contesten.

### Decisiones y por qué

1. **Preguntar en vez de mandar, con el patrón que ya existía.** «¿Te gustaría ver más opciones?»
   lleva tiempo haciendo exactamente esto un paso más adelante: pregunta, botón, y la búsqueda solo
   ocurre si alguien la pide. La oferta de catálogo es ese mismo mecanismo aplicado a la primera
   tanda de productos, no un mecanismo nuevo.

2. **`Find product or service` no pregunta.** Quien escribe «¿dónde consigo miel cruda?» ya pidió el
   catálogo. Preguntárselo otra vez sería fricción pura y haría la conversación más larga para
   llegar al mismo sitio. La oferta solo aparece donde el catálogo se sentía invasivo: las cuatro
   intenciones de pilar.

3. **La oferta es la sesión que ya existía, con una columna más.** `product_recommendations` guarda
   `intent`, `query`, `product_ids` y `created_at`: todo lo que hace falta para buscar más tarde ya
   se guardaba al buscar ahora. Lo único que faltaba era saber si la persona dijo que sí, y eso es
   `accepted_at`. La alternativa —deducir la oferta pendiente del último mensaje saliente del log—
   no habría necesitado migración, pero deja el estado implícito en una bitácora de texto y no
   permite contar cuántas ofertas se aceptan, que es justo la señal de producto que este slice
   quería producir.

4. **Una fecha y no un booleano.** Es la forma que ya tienen `user_practices.stopped_at` (0053) y la
   moderación de publicaciones (0040): el hecho lleva su cuándo pegado. Además de «sí quería», se
   podrá saber si el sí llega en el momento o al día siguiente.

5. **El relleno hacia atrás no es cosmético.** Sin `UPDATE ... SET accepted_at = created_at`, toda
   sesión anterior quedaría «ofrecida y sin contestar», y el primer «sí» de esas personas —semanas
   después, en otra conversación— reabriría una búsqueda de hace meses. Se rellena con `created_at`
   y no con `now()` para no afirmar que el histórico entero se aceptó el día del despliegue, que
   además arruinaría la métrica desde el primer día.

6. **Dos vías para decir que sí, porque ninguna basta sola.** La lista de palabras no cubre «de
   acuerdo» ni «me parece bien»; la clasificación del modelo se equivoca con «va» y «sale», que aquí
   significan sí. Se aceptan las dos: intención `Confirmation` con confianza > 0.5, o un mensaje
   corto con un sí dentro. Con un cortafuegos: una negación en la frase la descarta entera, porque
   sin él «si no me late» contaba como un sí.

7. **Aceptar no repite el consejo.** Va directo a buscar, igual que «ver más opciones». Quien
   contesta «sí» no está haciendo una consulta nueva: está contestando a lo que se le preguntó, y la
   consulta que vale para buscar es la de entonces, no el «sí».

8. **La oferta se guarda antes de enviarse.** Si falla el envío, lo que queda es una oferta que
   nadie vio —inofensiva—. Al revés quedaría un sí que no encuentra qué buscar.

9. **El mensaje lleva la instrucción de responder aunque en Telegram haya botón.** El botón es el
   camino corto, no el único, y en WhatsApp y Facebook `send_options_message` degrada a texto:
   escribir es lo único que se puede hacer ahí. La mención de la ubicación solo va a quien no la ha
   compartido; a quien ya la compartió, pedírsela otra vez es ruido.

10. **La pregunta de compromiso se apaga en los dos prompts del código, sabiendo que el código no es
    lo que manda.** La instrucción viva está en la tabla `prompts` y el texto del proveedor es solo
    la red de seguridad cuando la fila no existe. La fila la actualizó Jaime el mismo día sobre el
    prompt `id = 2`, y dejó una copia que **sí** conserva el gancho: esa copia es la semilla del
    slice 3, y volver a ella será cambiar el nombre al que apuntan
    `WHATSAPP_SYSTEM_INSTRUCTIONS_NAME` / `TELEGRAM_SYSTEM_INSTRUCTIONS_NAME`.

11. **Ofrecer prácticas para elegir se documentó como slice 2 y se dejó *después* del slice 3, no
    antes.** Es lo contrario del orden en que se pidió, y es a propósito: una lista de prácticas que
    no se pueden adoptar es una carta sin cocina. Elegir tiene que guardar algo (`user_practices`,
    que ya existe desde la 0053) para que ofrecer signifique algo.

12. **Pasos de BDD síncronos con `asyncio.run`.** pytest-bdd 8.1 no espera corrutinas: un paso
    `async def` se habría quedado sin ejecutar fingiendo que pasó. Es lo que ya hacía
    `test_dynamic_prompts.py`.

### Ficheros tocados

Nuevos:

- `app/use_cases/messages/offer.py` — el texto de la oferta, su botón, su ventana y el
  reconocimiento de un sí.
- `alembic/versions/0056_2026-09-16_add_recommendation_accepted_at.py`.
- `features/catalog_on_request.feature`, `docs/features/catalog-on-request.md`, esta bitácora.
- `tests/bdd/step_defs/test_catalog_on_request.py`, `tests/unit/test_catalog_offer.py`.

Modificados:

- `app/use_cases/messages/orchestrator.py` — el flujo se bifurca: quien pidió catálogo recibe
  catálogo; quien preguntó por un pilar recibe consejo, práctica y **oferta**.
- `app/use_cases/messages/session.py` — reconoce la aceptación (botón y texto) y deja de repetir el
  cálculo de edad y de ids vistos en tres sitios.
- `app/use_cases/messages/search.py` — `open_offer` abre la sesión sin buscar; buscar sobre una
  oferta pendiente la marca aceptada.
- `app/use_cases/messages/response.py` — `send_catalog_offer`, con botón en Telegram y texto en el
  resto, guardada como cualquier otra respuesta.
- `app/domain/ports/repositories.py` — `create(accepted=...)` y `mark_accepted`.
- `app/infrastructure/db/models/recommendation.py`, `app/infrastructure/db/repositories/recommendation.py`.
- `app/infrastructure/clients/prompts/hazlo_sano.py`, `.../telegram.py` — sin pregunta de
  compromiso y sin ofrecer productos dentro del consejo.
- `tests/mocks.py` — repositorio de recomendaciones en memoria; el mock de embeddings ahora recuerda
  qué se le pidió embeber.
- `pyproject.toml` — registrada la marca `slice-1` que pytest-bdd genera desde la etiqueta.

### Validación

| comando | resultado |
| --- | --- |
| `uv run pytest tests/bdd/step_defs/test_catalog_on_request.py -q` (antes de implementar) | 5 failed, 2 passed — rojo por el motivo buscado: el bot mandaba productos sin preguntar |
| `uv run pytest -q` | **153 passed, 2 failed** |
| `uv run pytest -q --deselect tests/test_search_golden.py` | **152 passed, 3 deselected** |
| `uv run ruff check app tests alembic scripts` | 5 errores, **los 5 preexistentes** en `2026_04_19_1424-b2e05c09c374_add_logo_url_to_seller.py` (`UP035`, `I001`, `UP007`×3). Sobre `app/use_cases app/domain app/infrastructure/db tests`: *All checks passed* |
| `uv run ruff format --check` sobre los ficheros de este slice | 16 already formatted (se reformatearon dos líneas propias en `search.py` y en el fichero de pasos) |
| `uv run alembic heads` | `0056_2026_09_16 (head)` — una sola cabeza |
| `uv run alembic current` | `0055_2026_09_07` — la base compartida **no** se tocó |
| `uv run alembic check` | `FAILED: Target database is not up to date`, que es exactamente lo esperado con la migración sin aplicar |

**Los 2 fallos de `tests/test_search_golden.py` son previos a este slice.** Se comprobó: con el
árbol limpio (`git stash -u`) fallan igual. Hablan con la base compartida por SQL y lo que afirman
es el estado de los datos —«210 productos siguen sin indexar»—, no código de este cambio.

**Lo que no se pudo verificar:** que la migración aplique de verdad. `alembic upgrade head` solo se
puede correr contra la base compartida, que es parada obligatoria. La `0056` está escrita y
encadenada, pero **no ejecutada**.

### Desviaciones del roadmap

- El slice 2 del documento (ofrecer prácticas para elegir) quedó descrito **después** del slice 3
  (guardar la adopción), invirtiendo el orden en que se pidieron. La razón está en la decisión 11.
- Se añadió al prompt una segunda instrucción que no estaba en el checkpoint: no ofrecer productos
  dentro del consejo. Sin ella, el modelo seguía diciendo «puedo buscarte opciones» y la oferta de
  después quedaba repetida.

### Recap

El bot ya no vende sin preguntar. En los cuatro pilares contesta con el consejo, la práctica y **una
pregunta**: si quiere que busquemos productos y servicios. Solo si contesta que sí —con el botón en
Telegram o escribiendo en cualquier canal, dentro de la hora siguiente— se hace la búsqueda, con la
consulta original y no con el «sí». Quien pide un producto con todas sus letras lo sigue recibiendo
directo. La pregunta de compromiso se apagó, y cada oferta queda registrada como ofrecida o como
aceptada, que es la primera vez que se puede medir cuánta gente quiere el catálogo.

Falta aplicar la `0056`. La rama es `feat/catalog-on-request` y **no hay commit**: `AGENTS.md`
prohíbe commitear sin que se pida.

### Próximos pasos (opciones)

1. **Aplicar la `0056` a la base compartida.** Es lo único que falta de este slice y necesita tu
   aprobación. Se puede revisar antes con `uv run alembic upgrade head --sql`. **Va antes que el
   despliegue de la imagen:** el modelo ya declara `accepted_at`, así que el bot nuevo contra la
   base vieja fallaría en cada `INSERT` de recomendación.
2. **Medir la oferta al cabo de unas semanas.** `SELECT count(*) FILTER (WHERE accepted_at IS NULL)`
   contra `product_recommendations` responde por primera vez qué proporción de la gente quiere el
   catálogo. Si casi nadie acepta, el problema no era el volcado sino el catálogo.
3. **Slice 3: guardar la práctica adoptada** en `user_practices` con `source` del canal, que es lo
   que reabre la pregunta de compromiso con sentido.
4. **Decidir los dos pendientes** del documento: si la oferta se manda cuando no hubo práctica, y si
   un «no» explícito debe cerrarla en vez de dejarla caducar.

**Pendiente de tu parte:** cuándo se aplica la migración, y si quieres commit en esta rama.

## Slice 1b — Que la búsqueda encuentre lo que la oferta prometió (2026-09-17)

### Objetivo

La primera prueba en producción dejó el slice 1 a medias: el mecanismo de la oferta funcionó —cuatro
ofertas, cuatro aceptaciones con botón— y tres de esas cuatro búsquedas devolvieron cero o un
producto. Preguntar y no encontrar nada es peor que no preguntar: antes el volcado era invasivo,
ahora era una promesa rota.

### Decisiones y por qué

1. **El problema no era el catálogo, y se comprobó.** El 2026-09-17 se indexaron desde comida-justa
   los 29 productos que faltaban. Las tres consultas siguieron dando 0, 1 y 0, con los seis vecinos
   más cercanos idénticos. Lo que falla es el texto con el que se busca, no lo que hay en el índice.

2. **Concatenar los mensajes del bot era lo intuitivo y es peor.** Medido con los textos reales: el
   consejo de sueño (806 caracteres) empuja la búsqueda hacia *Suero natural*, *Green Cleans* y *Pan
   de Masa Madre* —comida— y expulsa al Triptófano y a las sales de lavanda. El embedding de un
   texto largo es un promedio que se desliza hacia el centro de masa del catálogo. La práctica lo
   empeora otro poco: es lenguaje de conducta, no de producto.

3. **Lo que gana es destilar: que el modelo diga qué buscar.** En esa misma conversación ya lo había
   escrito —«como cortinas opacas o tés relajantes»— y el backend lo tiraba. Ahora va en
   `entities.search_terms` y de ahí sale la consulta.

4. **No se concatena el mensaje de la persona,** y esta fue la sorpresa: «No tiene más comida?»
   **empeora** el resultado (5 candidatos a 0.304 en vez de 10 a 0.280) porque es una pregunta, y su
   vecino más cercano en el catálogo era *Libro ¿Qué come tu hijo?*. El embedding captura la forma
   interrogativa, no solo el tema.

5. **Se mantiene el sufijo con la intención en inglés.** `términos + intent` gana a `términos` solos
   en tres de los cuatro turnos medidos (5 vs 2, 10 vs 9, 76 vs 58).

6. **Recorte a 200 caracteres.** No es cosmético: es la misma razón de la decisión 2. Sin él, un
   modelo que se explaye mete prosa donde deben ir sustantivos y devuelve la búsqueda al problema
   que este slice arregla.

7. **Devolver `None` es una respuesta legítima.** Sin términos —prompt viejo, campo vacío, un número
   donde debía ir texto— se busca con el mensaje, que es lo que el bot hizo siempre. Ningún JSON mal
   formado puede tumbar una búsqueda.

8. **`query` guarda los términos, no la pregunta.** Es con lo que hay que volver a buscar cuando la
   persona diga que sí, minutos después. La pregunta humana no se pierde: vive en `messages`.

9. **El umbral no se toca.** 0.35 cortaba justo en medio de la banda genérica (0.34–0.41). Con
   términos buenos los aciertos caen a 0.27–0.33, así que primero se mide en producción y después se
   decide, si hace falta.

### Ficheros tocados

- `app/use_cases/messages/search.py` — `search_terms()` y `MAX_TERMS_LENGTH`.
- `app/use_cases/messages/orchestrator.py` — la consulta sale de los términos cuando existen.
- `app/infrastructure/clients/prompts/telegram.py`, `.../hazlo_sano.py` — `search_terms` en el
  formato de salida, y la prohibición de ofrecer la búsqueda pasa a ser positiva.
- `features/catalog_on_request.feature`, `tests/bdd/step_defs/test_catalog_on_request.py`,
  `tests/unit/test_search_terms.py`, `pyproject.toml` (marca `slice-1b`).

### Validación

| comando | resultado |
| --- | --- |
| `uv run pytest tests/unit/test_search_terms.py ...` (antes de implementar) | ImportError — rojo por la razón buscada |
| `uv run pytest -q` | **165 passed, 1 xfailed** |
| `uv run ruff check app tests` | All checks passed |
| `uv run ruff format --check` | 34 files already formatted |

El `xfail` que queda son los dos `[PRUEBA]`, que no se indexan: se sacan del catálogo.

**Lo que no se puede verificar desde aquí:** que el modelo emita `search_terms` útiles. Eso se mide
en la próxima conversación real, y la fila de `prompts` hay que actualizarla a mano.

### Recap

La oferta ya no promete lo que no puede cumplir. El mismo impulso que le hacía ofrecer la búsqueda
por su cuenta —imposible de apagar con un bullet, porque enfrente tiene una sección entera titulada
«Bridge & Connector»— ahora tiene un sitio donde ir: un campo del JSON que sí mueve la búsqueda.
Medido sobre las consultas reales de ayer: 0→2 en sueño, 1→5 en alimentación, 0→10 en «no tiene más
comida?», 54→76 en proteína.

### Próximos pasos (opciones)

1. **Pegar las dos líneas en la fila `prompts` id=2.** Sin eso el modelo no emite `search_terms` y el
   backend sigue buscando con el mensaje: el código nuevo no rompe nada, pero tampoco cambia nada.
2. **Volver a probar la conversación** y mirar `product_recommendations.query`: ahí se ve, sesión a
   sesión, con qué se buscó de verdad.
3. **Decidir el umbral** con esos datos en la mano.
4. **Sacar los dos `[PRUEBA]` del catálogo**, que es lo único que queda del indexado.

## Merge con `main` — dos implementaciones del mismo slice (2026-09-18)

### Objetivo

Traer esta rama a `main` sin dejar el bot con dos mecanismos de oferta compitiendo. Mientras aquí
se entregaban los slices 1 y 1b, en otra computadora se entregó
`docs/features/product-vs-advice-intent.md`, que resuelve el **mismo** problema —preguntar antes de
volcar el catálogo— y llegó antes a `main`, desplegada en la imagen `v0.1.94`.

### Lo que había en cada lado

| | `main` (product-vs-advice-intent) | esta rama (catalog-on-request) |
| --- | --- | --- |
| Marcar la oferta pendiente | `product_ids` vacío + menos de 1 h | `accepted_at IS NULL` (migración `0056`) |
| Rutear a producto | `Find product or service` **o `seeks_product`** | solo `Find product or service` |
| Con qué se busca | el mensaje original | **`entities.search_terms`** del modelo |
| Cómo se acepta | intent `Confirmation` o botón | `Confirmation`, botón, **o lista de síes** |
| Presentación de la oferta | cierre del propio consejo + botón en Telegram | mensaje aparte con botón |

### Decisiones y por qué

- **Base `main`, injertos de aquí.** `main` ya estaba desplegada y traía 667 líneas de pruebas
  sobre la composición del mensaje. Rehacer eso para imponer la presentación de esta rama era
  trabajo sin cambio de comportamiento: las dos preguntan lo mismo.
- **Se descarta el mensaje de oferta aparte** (`send_catalog_offer`, `build_offer_text`) y el
  `callback_data = "search_products"`. Mantener ambos habría dado dos preguntas seguidas después
  de cada consejo. Queda el cierre integrado de `compose_advice_message` más
  `send_advice_confirmation_button`, con `callback_data = "confirm_advice_search"`.
- **Se conserva `accepted_at`, y además arregla un fallo real de `main`.** El criterio de `main`
  para «oferta pendiente» era que la sesión no tuviera productos. Pero
  `search_and_update_session` deja `product_ids` vacío también cuando la búsqueda **no encontró
  nada**: esas ofertas seguían contando como pendientes y un segundo «sí» repetía la misma
  búsqueda fallida. Y son justo las consultas de pilar las que más vuelven vacías — es lo que
  midió el slice 1b. Con `accepted_at`, aceptar cierra la oferta encuentre o no encuentre.
- **Se conserva `search_terms` entero.** Es lo único medido que mueve el resultado de la búsqueda
  (0→2, 1→5, 0→10, 54→76 sobre las consultas reales del 2026-09-16). `main` no lo tenía.
- **Se conserva la lista de síes** (`offer.is_affirmative`). El botón solo existe en Telegram; en
  WhatsApp y Facebook escribir «va» es la única forma de aceptar, y el modelo clasifica «va» y
  «sale» como cualquier cosa menos `Confirmation`. `session.py` fuerza la intención a
  `Confirmation` cuando hay una oferta viva sin contestar y el texto es un sí corto.
- **`offer.py` se queda como el sitio único** de las constantes compartidas: el `callback_data`, el
  título del botón, la ventana de la oferta y el criterio `is_pending_offer`. `session.py`,
  `response.py` y `orchestrator.py` leen de ahí en vez de repetir literales que tienen que
  coincidir.
- **El golden se compara por distancia** (lo de esta rama) y no por puesto (lo de `main`). El
  arreglo de `main` —acotar el filtro de ids a cada consulta— resolvía un problema que solo existe
  comparando orden: buscando cada id esperado en el diccionario de **su** consulta, el vecino ajeno
  nunca entra en la comparación. Los datos del golden recapturados por `main` traen `dist`, así que
  la comparación por distancia funciona sobre ellos sin recapturar nada.
- **Se retira el `xfail(strict=True)`** de `test_every_product_on_sale_is_indexed_in_spanish`. Los
  dos productos `[PRUEBA]` ya no están a la venta, la prueba pasa, y el propio docstring decía que
  ese era el momento de quitarlo.

### Ficheros tocados

| Fichero | Qué |
| --- | --- |
| `app/use_cases/messages/offer.py` | Recortado: fuera `build_offer_text` y el mensaje aparte; `OFFER_CALLBACK` pasa a `confirm_advice_search`; entra `is_pending_offer` |
| `app/use_cases/messages/session.py` | Base de `main` + lectura única de `get_last_by_user`, helpers `_is_live`/`_seen_ids`, y la aceptación por texto que fuerza `Confirmation` |
| `app/use_cases/messages/orchestrator.py` | Base de `main` + búsqueda con `search_terms`, oferta vía `open_offer` (nace sin aceptar), y `_pending_advice_offer` mirando `accepted_at` |
| `app/use_cases/messages/response.py` | Fuera `send_catalog_offer`; el botón usa las constantes de `offer.py` |
| `app/infrastructure/clients/prompts/{telegram,hazlo_sano}.py` | Conviven `entities.search_terms` y `seeks_product` en el mismo JSON |
| `tests/unit/test_message_use_cases.py` | El helper `_pending_advice_offer` fija `accepted_at` (un `MagicMock` lo inventaría); «oferta consumida» pasa a significar aceptada |
| `tests/unit/test_catalog_offer.py` | Apuntan al botón y al cierre de `main` en vez de al mensaje aparte |
| `tests/bdd/step_defs/test_catalog_on_request.py` | `OFFER_MARKER` alineado con el texto que de verdad se manda |
| `tests/test_search_golden.py` | Comparación por distancia + `xfail` retirado |
| `README.md` | Se queda `v0.1.94`, la de `main` |

Sin conflicto: la migración `0056` encadena de `0055`, que es la última de `main`. `alembic heads`
devuelve una sola cabeza.

### Validación

| Comando | Resultado |
| --- | --- |
| `pytest -q --ignore=tests/unit/test_publish_cli.py` | **178 passed** (`main` sola daba 153) |
| `ruff check` sobre lo tocado | All checks passed |
| `ruff format --check` sobre lo tocado | 13 files already formatted |
| `alembic heads` | `0056_2026_09_16 (head)`, cabeza única |

`tests/unit/test_publish_cli.py` no se pudo recolectar: falta `yaml` en el venv local. Es
preexistente, ajeno a este merge, y pasa igual en `main`.

`ruff check` y `ruff format --check` sobre **todo** el árbol siguen dando 5 errores y 18 ficheros
por reformatear, exactamente los mismos que en `main` antes del merge: son deuda preexistente en
migraciones viejas y en `app/core/config.py`, `app/infrastructure/clients/*`, etc. Este merge no
añade ninguno.

### Desviaciones del roadmap

- El slice 1 de este documento describía la oferta como un mensaje aparte. Se entrega como cierre
  del mensaje de consejo. El comportamiento observable —se pregunta, no se vuelca— es el mismo, y
  los escenarios de `features/catalog_on_request.feature` siguen valiendo tal cual porque están
  escritos a nivel de conversación y no de canal.
- El slice 1 no contemplaba `seeks_product`. Viene de la otra rama y se conserva: cubre el caso
  «quiero comer algo con huevos, ¿tienes algo?», que caía al pilar y respondía con consejo.

### Recap

Las dos ramas hacían lo mismo por caminos distintos. Del lado de `main` sobrevive cómo se
pregunta; de este lado, con qué se busca y cómo se sabe que alguien contestó. El `accepted_at`
que motivó el merge no era solo una métrica: era también el arreglo del bucle en el que caía una
oferta aceptada cuya búsqueda volvía vacía.

### Próximos pasos (opciones)

1. ~~**`alembic upgrade head` contra la base compartida**~~ ✅ **Ya estaba aplicada.** Al
   comprobarlo el 2026-09-18 la base ya devolvía `0056_2026_09_16 (head)` y
   `product_recommendations.accepted_at` ya existía — se aplicó desde la rama o desde la otra
   computadora, y esta bitácora se escribió dando por hecho que seguía pendiente.

   **Efecto secundario que conviene conocer:** mientras la base apunta a `0056`, cualquier
   checkout que no tenga ese fichero no puede correr alembic —
   `Can't locate revision identified by '0056_2026_09_16'`. Le pasaba a `main` antes de este
   merge. No es un daño, es el puntero de la base por delante del código; se resuelve trayendo
   el merge.

   **`alembic check` no sirve de guardia en este repo**, con o sin este merge: la base la
   comparten el bot y el sitio, y `Base.metadata` del backend no declara las ~40 tablas del sitio
   (`posts`, `practices`, `pillars`, `habit_*`…), así que autogenerate propone borrarlas todas y
   recrear `products`, que se dio de baja. Lo único que reporta sobre `product_recommendations`
   es un `modify_type` de `user_id` (TEXT vs String) que ya existía.
2. **Actualizar la fila `prompts` id=2** con `search_terms` y `seeks_product` juntos. Los dos
   campos viven ahora en el mismo JSON, y los fallbacks del código son la red de seguridad, no lo
   que produce las respuestas.
3. **Desplegar la imagen** — después de la migración, nunca antes.
4. **Medir `accepted_at`**: qué porcentaje de ofertas se acepta, y cuánto tarda la gente en
   contestar. Es la pregunta de producto que hasta ahora no se podía contestar.
5. **Decidir el umbral** de `RECOMMENDATION_SEMANTIC_SIMILARITY_THRESHOLD` con los datos que deje
   `search_terms` en producción.
