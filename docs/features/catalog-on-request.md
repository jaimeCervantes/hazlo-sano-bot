# Catálogo a petición — que el bot pregunte antes de recomendar productos

> **Estado: slice 1 y 1b entregados y fusionados con `main` el 2026-09-18.**
>
> Esta entrega se desarrolló en paralelo con `docs/features/product-vs-advice-intent.md`, que
> atacaba el mismo problema desde otra computadora y llegó primero a `main`. Al fusionarlas ganó
> la **presentación** de aquella —el consejo cierra con la pregunta y Telegram añade un botón— y
> la **mecánica** de esta: `accepted_at` para saber si la oferta se contestó, y
> `entities.search_terms` para buscar con lo que el modelo propone. Lo que este documento decía
> sobre un mensaje de oferta aparte queda descrito abajo con lo que de verdad se hizo.
>
> **La migración `0056` ya está aplicada** en la base compartida: `alembic current` devuelve
> `0056_2026_09_16 (head)` y `product_recommendations.accepted_at` existe (verificado el
> 2026-09-18). Este documento decía lo contrario porque se escribió antes de aplicarla.

## Contexto

- **Problem:** una consulta de pilar produce hoy tres bloques de mensajes que no se hablan entre sí.
  El primero cierra con una pregunta de compromiso —«¿a qué hora vas a correr mañana?»— que abre un
  hilo que el bot no puede sostener: no guarda la respuesta, no la recuerda y no da seguimiento. El
  segundo es la práctica, que llega como si la pregunta no existiera. El tercero es un volcado de
  productos que nadie pidió. La conversación empieza en consejo y termina en catálogo.
- **Savings:** se dejan de enviar hasta `RECOMMENDATION_FINAL_LIMIT` mensajes de producto por sesión
  a quien no los quería —coste de API y de paciencia— y se deja de prometer un seguimiento de
  hábitos que no existe. A cambio queda una señal medible que hoy no se tiene: cuánta gente **pide**
  el catálogo cuando se le ofrece.
- **Why:** primero qué hacer, después qué hay cerca para hacerlo, y solo si lo piden. Es la misma
  composición que el sitio hace en la sección local de cada pilar. Y deja el terreno limpio para el
  día que la pregunta de acción vuelva: volverá cuando haya dónde guardar la respuesta
  (`user_practices`, migración `0053`), no antes.

## Lo que pasa hoy, mensaje por mensaje

| # | Mensaje | Quién lo decide | Problema |
| --- | --- | --- | --- |
| 1 | `response_text` del modelo | La instrucción de sistema en la tabla `prompts` | Cierra con una pregunta de compromiso que nadie responde ni se guarda |
| 2 | La práctica, con su ancla y sus estudios | `PracticeAdvisor` | Ninguno: es lo que se quería |
| 3 | 1–3 fichas de producto | `MessageUseCases.handle`, sin preguntar | Nadie las pidió. Convierte el consejo en venta |
| 4 | «¿Te gustaría ver más opciones?» (solo Telegram) | `MessageResponder.send_products` | Ninguno: ya es una pregunta, y se responde con un botón |

El mensaje 4 es la prueba de que el patrón funciona: pregunta, botón, y la búsqueda ocurre solo si
la persona la pide. Este slice le aplica lo mismo al mensaje 3.

## Slice 1 — La oferta sustituye al volcado (este)

### 1. La pregunta de compromiso se apaga

Una instrucción explícita en los dos proveedores de prompt: no cerrar pidiendo que la persona se
comprometa a una acción o a una hora concretas, y no ofrecer productos dentro del consejo —eso lo
pregunta el mensaje siguiente. El consejo termina en el consejo.

> ⚠️ **La instrucción viva está en la tabla `prompts`, no en el código.**
> `HazloSanoPromptProvider` y `TelegramPromptProvider` solo devuelven su texto por defecto cuando la
> fila no existe, así que lo del código es la red de seguridad, no lo que produce las respuestas.
>
> **Ya hecho (2026-09-16):** el prompt `id = 2` quedó sin el *micro commitment hook*, y se creó otra
> fila que **sí** lo conserva. Esa fila es la semilla del slice 3: el día que haya dónde guardar la
> respuesta, volver a la versión con gancho es cambiar el nombre que apuntan
> `WHATSAPP_SYSTEM_INSTRUCTIONS_NAME` / `TELEGRAM_SYSTEM_INSTRUCTIONS_NAME`, no reescribir un
> prompt ni desplegar código.

### 2. Una oferta en vez del catálogo

Para las cuatro intenciones de pilar, el consejo y la práctica van en **un solo mensaje** que
cierra preguntando (`compose_advice_message`, en `practices.py`):

> ¿Buscamos juntos productos o servicios cerca de ti para esto? Contéstame *sí* y te muestro
> opciones. 🔎

En Telegram se añade además un botón (`callback_data = "confirm_advice_search"`,
`send_advice_confirmation_button`), que es lo que ya hace `send_options_message` para «ver más
opciones». No se envía ningún producto todavía.

> **Corregido en el merge del 2026-09-18.** La versión original de este slice mandaba la oferta
> como un **mensaje aparte** con `callback_data = "search_products"`. Se descartó a favor del
> cierre integrado de `product-vs-advice-intent`, que ya estaba desplegado: son dos formas de
> preguntar lo mismo y mantener las dos habría dado dos preguntas seguidas.

**Quien ya pidió un producto no pregunta.** Vale para la intención `Find product or service` y
también cuando el modelo marca `seeks_product: true` sobre una intención de pilar — «quiero comer
algo con huevos» es del pilar de alimentación y aun así pide catálogo. Quien escribe «¿dónde
consigo miel cruda?» ya pidió el catálogo; preguntárselo otra vez es fricción. Ahí la búsqueda
sigue siendo directa.

### 3. Cómo se acepta, por canal

| Canal | Aceptar | Por qué |
| --- | --- | --- |
| Telegram | Botón `confirm_advice_search`, o texto afirmativo | El botón es el camino corto; el texto sigue valiendo porque nadie está obligado a pulsarlo |
| WhatsApp / Facebook | Texto afirmativo | No hay botón ahí, así que la única respuesta posible es escribir — y por eso el cierre del consejo dice explícitamente «Contéstame *sí*» |

Afirmativo = el resolutor devuelve intención `Confirmation`, o el texto es uno de los sí de siempre
(`sí`, `si`, `dale`, `ok`, `va`, `claro`, `busca`, `sale`, `por favor`, `yes`). Las dos vías, porque
el modelo puede clasificar «va» como otra cosa y la lista puede no cubrir cómo escribe la gente.

Aceptar **no** vuelve a mandar consejo ni práctica: va directo a buscar, igual que hace hoy «ver más
opciones».

### 4. Dónde vive la oferta pendiente

En la sesión que ya existe. `product_recommendations` guarda `user_id`, `intent`, `query`,
`product_ids` y `created_at`: todo lo que hace falta para buscar después es lo que ya se guarda al
buscar ahora. Lo único que falta es saber si la persona dijo que sí.

| Objeto | Definición | Por qué |
| --- | --- | --- |
| `product_recommendations.accepted_at` | `timestamptz NULL` | Nulo = ofrecido y sin respuesta. Con fecha = la persona pidió el catálogo. Es la métrica de producto que hoy no existe |
| Backfill en `upgrade()` | `UPDATE ... SET accepted_at = created_at` | Sin él, las sesiones anteriores quedarían «pendientes» y un «sí» de mañana reabriría una búsqueda de hace meses. Aquellas se entregaron sin preguntar: su aceptación es su creación |

La oferta caduca a la hora, que es la misma ventana que ya usa `SessionResolver` para decidir si una
sesión sigue viva. Una oferta de ayer no la revive un «sí» de hoy.

### Criterios de aceptación

1. Con intención de pilar y confianza > 0.5, el bot envía consejo, práctica y oferta, y **cero**
   productos.
2. Con una oferta pendiente de menos de una hora, aceptar dispara la búsqueda con la consulta
   **original** y envía los productos encontrados.
3. Aceptar marca `accepted_at`; una segunda aceptación sobre la misma oferta no la reabre.
4. Ignorar la oferta —escribir otra cosa— no envía productos.
5. `Find product or service` sigue buscando y enviando productos sin preguntar.
6. «Ver más opciones» (`more_recommendations`) sigue funcionando igual: la oferta no lo toca.
7. `upgrade()` es aditiva y `downgrade()` deshace exactamente lo que creó.

### Qué NO hace este slice

- No guarda hábitos, no recuerda nada y no pregunta qué va a hacer la persona. Esa pregunta se apaga
  aquí y vuelve en el slice 3, cuando haya dónde guardar la respuesta.
- No cambia el catálogo de prácticas, ni el umbral, ni cuántas se ofrecen (una).
- No toca `user_practices` ni `habit_repetitions`.

## Slice 1b — Que la búsqueda encuentre lo que la oferta prometió (este)

La primera prueba en producción (2026-09-16, 20:44–20:48) dejó el slice 1 en evidencia: **el
mecanismo funciona y lo que viene después, no**. Cuatro ofertas, cuatro aceptaciones con botón — y
tres de esas cuatro búsquedas devolvieron cero o un producto.

| lo que se preguntó | con qué se buscó | candidatos bajo el umbral 0.35 |
| --- | --- | --- |
| «Sueño y descanso» | `Sueño y descanso. Sleep and rest` | **0** (el más cercano, Triptófano, a 0.383) |
| «Alimentación» | `Alimentación. Natural and nutritious food` | 1 (Jugo Verde, 0.344) |
| «No tiene más comida?» | `No tiene más comida?. Natural...` | **0** (el más cercano: *Libro ¿Qué come tu hijo?*) |
| «Quiero algo con proteina» | `Quiero algo con proteina. Find product...` | 54 ✅ |

Preguntar y no encontrar nada es **peor** que no preguntar: la oferta crea una expectativa que el
catálogo no cumple. Antes el volcado era invasivo; ahora es una promesa rota.

### Por qué falla: se busca con una palabra de pilar

Una consulta genérica («Alimentación») queda a **0.34–0.41 de todos los productos a la vez**,
mientras que un pedido concreto («proteína») queda a 0.30. El umbral corta justo en medio de esa
banda. Y no es un problema de catálogo: el 2026-09-17 se indexaron 29 productos que faltaban y esas
mismas tres consultas siguieron dando 0, 1 y 0 — con los seis vecinos más cercanos idénticos.

Tampoco se arregla metiendo los mensajes del bot en la búsqueda, que era lo intuitivo. Medido con
los textos reales: el consejo de sueño (806 caracteres) empuja la búsqueda hacia *Suero natural*,
*Green Cleans* y *Pan de Masa Madre* — comida — y expulsa al Triptófano y a las sales de lavanda.
**El embedding de un texto largo es un promedio**, y ese promedio se desliza hacia el centro de masa
del catálogo, que aquí es alimentación. Añadir la práctica lo empeora un poco más: es lenguaje de
conducta, no de producto.

### Lo que sí funciona: que el modelo diga qué buscar

En esa misma conversación el modelo **ya escribió** los términos buenos y el backend los tiró:

> «¿Deseas que busquemos recursos o productos locales que faciliten tu higiene del sueño, **como
> cortinas opacas o tés relajantes**?»

Buscar con `cortinas opacas, té relajante, antifaz, sales de lavanda` devuelve las sales a 0.333.
Buscar con `comida preparada, ensaladas, pollo, desayunos naturales` devuelve la Pechuga asada a
**0.272**, que es justo lo que la persona esperaba ver.

Así que el mismo impulso que hoy le hace ofrecer la búsqueda por su cuenta —y que el prompt no logra
apagar, porque una sección entera titulada «Bridge & Connector» pesa más que un bullet— pasa a tener
un sitio donde ir: un campo del JSON.

| composición | sueño | alimentación | «más comida?» | proteína |
| --- | --- | --- | --- | --- |
| mensaje + intent (hoy) | 0 | 1 | 0 | 54 |
| **términos + intent (este slice)** | **2** | **5** | **10** | **76** |
| mensaje + términos + intent | 2 | 11 | 5 | 58 |

Se elige `términos + intent` y **no** se concatena el mensaje: «No tiene más comida?» es una
pregunta, y su vecino más cercano era un libro con una pregunta en el título. El embedding captura
la forma, no solo el tema, y meterla empeora el resultado (5 candidatos a 0.304 en vez de 10 a
0.280).

### Qué cambia

| dónde | cambio |
| --- | --- |
| Prompt (tabla `prompts` y los dos fallbacks del código) | `entities.search_terms`: 3–6 sustantivos concretos de productos o servicios que ayudarían. Y la prohibición de ofrecer la búsqueda pasa a ser **positiva**: no la ofrezcas, ponla ahí |
| `app/use_cases/messages/search.py` | `search_terms()` normaliza lo que venga (lista o cadena), lo recorta a 200 caracteres y devuelve None si no hay nada |
| `app/use_cases/messages/orchestrator.py` | La oferta se abre y la búsqueda directa se hace con los términos cuando existan; si no, con el mensaje, exactamente como hoy |
| `product_recommendations.query` | Guarda los términos, que es con lo que hay que volver a buscar al aceptar. La pregunta humana no se pierde: vive en `messages`, que es su sitio |

**Sin migración.** El recorte a 200 caracteres no es decorativo: sin él, un modelo que se explaye
mete prosa donde deben ir sustantivos, y la prosa mide peor — que es justo lo que este slice acaba
de medir.

### Criterios de aceptación

1. Con `entities.search_terms`, la oferta se abre con esos términos y aceptarla busca con ellos.
2. Sin `search_terms` —modelo viejo, campo vacío o basura— se busca con el mensaje, como hoy.
3. `Find product or service` también usa los términos cuando existen.
4. Los términos se normalizan: lista o cadena, sin espacios de más, recortados, `None` si quedan
   vacíos.
5. El umbral **no se toca** en este slice: primero se mide en producción con términos buenos.

## Slice 2 (@future) — Ofrecer prácticas del pilar, no preguntar qué vas a hacer

En vez de «¿qué vas a hacer mañana?», dar a elegir entre prácticas concretas del pilar:

- La fuente ya existe: `practices`, `practice_pillars` y `pillar_themes` (migraciones `0049`–`0054`),
  y `PracticeRepository.recommend` ya sabe traer varias filtrando por pilar.
- Hoy `_PRACTICES_PER_ANSWER = 1` a propósito: quien escribe «no puedo dormir» a las once no quiere
  elegir. Ofrecer una lista solo tiene sentido **si elegir hace algo** — es decir, después del
  slice 3, no antes. Un menú de opciones que no se puede adoptar es una carta sin cocina.
- Presentación: `send_options_message` con una opción por práctica (`callback_data = practice:<key>`)
  en Telegram; en WhatsApp hay que decidir si basta la lista de texto o se esperan botones nativos.

## Slice 3 (@future) — La pregunta de acción vuelve, con memoria

Condición para reabrirla: que responder sirva de algo.

- **Adoptar:** `user_practices` (migración `0053`) es exactamente esta tabla —`user_id`,
  `practice_id`, `started_at`, `stopped_at`, `source`— y `source` ya admite `telegram` y `whatsapp`.
  `users` es una sola tabla para el sitio y para el bot, así que empezar una práctica por chat y
  verla en la web es un `INSERT`, no un modelo nuevo.
- **Repetir:** `habit_repetitions` (migración `0034`) impone un aporte por pilar y por día. Que el
  chat escriba ahí es una decisión de producto —marcar una práctica de sueño cuenta como haber
  practicado el pilar del sueño— y merece decidirse aparte.
- **Recordar:** hace falta un disparador programado que este backend hoy no tiene (solo reacciona a
  webhooks), y en WhatsApp fuera de la ventana de 24 h únicamente se puede escribir con plantilla
  aprobada. Eso es lo caro de este slice, no la tabla.
- **Preguntar:** recién entonces la pregunta de compromiso vuelve al final del mensaje, y su
  respuesta se guarda.

Orden obligatorio: 3 antes que 2. Elegir entre prácticas no significa nada hasta que elegir se
guarde.

## Cómo llega esto a producción

1. ~~`alembic upgrade head` contra la base compartida~~ ✅ **Ya aplicada.** La base está en
   `0056_2026_09_16` y `accepted_at` existe. Ojo con el efecto secundario: cualquier checkout que
   **no** tenga el fichero `0056` —`main` antes de este merge, por ejemplo— ya no puede correr
   ningún comando de alembic, porque no sabe resolver la revisión que la base declara
   (`Can't locate revision identified by '0056_2026_09_16'`). Se arregla solo al traer el merge.
2. Actualizar la instrucción de sistema en la tabla `prompts` para que deje de pedir un compromiso.
   ✅ Hecho el 2026-09-16 sobre el prompt `id = 2`, con una copia aparte que conserva el gancho.
3. Desplegar la imagen.

El orden importa: primero la migración, después la imagen. Al revés, el bot nuevo escribiría en una
columna que todavía no existe.

## Pendiente de decisión

- **Si la oferta se manda cuando no se encontró práctica.** Hoy sí: el catálogo es útil aunque el
  consejo no haya salido. Si resulta ruidoso, es un `if`.
- **Si un «no» explícito debe cerrar la oferta** en vez de dejarla caducar sola. Cerrarla permitiría
  medir rechazos, pero obliga a confiar en la clasificación de `Negation`.
