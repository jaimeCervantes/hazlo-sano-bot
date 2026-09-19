# Separar consejo de búsqueda de producto por intención

> **Convergió con `docs/features/catalog-on-request.md` el 2026-09-18.** Aquella rama atacaba el
> mismo problema desde otra computadora. Del merge sobrevive de aquí la composición del mensaje
> (consejo + práctica en uno, cerrando con la pregunta) y `seeks_product`; y de allá la mecánica:
> `product_recommendations.accepted_at` (migración `0056`) para saber si la oferta se contestó, y
> `entities.search_terms` para buscar con los sustantivos que propone el modelo. La bitácora del
> merge está en `docs/features/catalog-on-request-bitacora.md`.

## Contexto

- **Problem:** el bot no distingue "quiero comprar/encontrar X" de "quiero consejo sobre X". Hoy,
  cuando el clasificador de intención asigna un mensaje de producto concreto (p.ej. "quiero miel",
  "tienes algo con proteína") a uno de los 4 pilares en vez de a `Find product or service`, el bot
  antepone un mensaje de consejo (`response_text` del LLM) y luego uno de práctica+estudio antes de
  llegar a los productos. Y cuando la intención sí es de consejo/guía, el bot igual dispara la
  búsqueda automática de productos en el mismo turno, en vez de preguntar primero.
- **Savings:** menos mensajes de ruido y respuesta más rápida para quien ya sabe qué quiere comprar;
  y para quien pide consejo, un solo mensaje claro (consejo + estudio) sin productos impuestos.
- **Why:** continúa la composición que ya persigue `PracticeAdvisor` — primero qué hacer, después
  qué comprar — pero sin mezclar ambas cosas en el mismo turno cuando la intención ya es clara.

## Alcance de este slice (slice 1)

Cambia únicamente la composición de la respuesta en `MessageUseCases.handle`
(`app/use_cases/messages/orchestrator.py`) según la intención resuelta:

- **Intención de producto** (`Find product or service`, confianza > 0.5): se omite el mensaje de
  consejo (`response_text`) y la práctica/estudio; se responde solo con productos o con el mensaje
  de "no encontrado".
- **Intención de pilar** (`Sleep and rest`, `Natural and nutritious food`,
  `Conscious movement and exercise`, `Emotional and psychological health`, confianza > 0.5): se
  combina el consejo (`response_text`) y la práctica/estudio (si existe) en **un solo** mensaje de
  salida, terminando con una pregunta fija sobre si quiere ver productos/servicios cercanos. No se
  dispara búsqueda de productos en este turno.
- **Todo lo demás** (confianza ≤ 0.5, otros intents, paginación "más"): sin cambios respecto al
  comportamiento actual.

También se ajusta el texto del intent `Find product or service` en los prompts (`telegram.py`,
`hazlo_sano.py`) para que el LLM lo use ante cualquier pedido de un producto/artículo concreto,
aunque pertenezca a un pilar — esta parte es ajuste de prompt (no determinista) y queda fuera de la
cobertura automatizada; se valida por revisión manual/logs de `ai_training_log`.

**Fuera de alcance de este slice:** qué pasa cuando el usuario confirma que sí quiere productos
después del mensaje de consejo. Eso requiere recordar el contexto (pilar/consulta) del turno de
consejo para dispararlo en la respuesta siguiente — queda como slice 2 (ver abajo).

## Slice 2 — confirmar tras un consejo dispara la búsqueda de ese pilar

Cuando el bot envía el mensaje de consejo (slice 1), además guarda una "oferta pendiente": una fila
de `product_recommendations` con el pilar (`intent`) y la consulta original (`query`) del usuario,
sin productos todavía (`product_ids: []`). Es el mismo mecanismo que ya usa el bot para recordar la
sesión de "más opciones", reutilizado como marcador de "consejo ofrecido, catálogo pendiente".

Cuando llega el siguiente mensaje y resuelve a intent `Confirmation`:

- Si existe una oferta pendiente de ese usuario, creada hace menos de 1 hora (misma ventana que ya
  usa la reutilización de sesión) y sin productos todavía, el bot busca productos usando el pilar y
  la consulta guardados (no el texto "sí" del usuario) y responde con las recomendaciones o el
  fallback de "no encontrado" — igual que el camino de producto del slice 1.
- Si no hay una oferta así (no existe, ya tiene productos, o es vieja), el bot responde como antes:
  con el `response_text` del LLM, sin buscar nada por su cuenta.

**Alcance:** solo el `orchestrator.py` (persistir la oferta pendiente al enviar el consejo, y
resolverla al recibir `Confirmation`). No cambia las demás intenciones.

> **Corregido el 2026-09-18.** Este slice se entregó sin tocar el esquema, marcando la oferta
> pendiente por «`product_ids` vacío». Ese criterio tenía un fallo: `search_and_update_session`
> deja `product_ids` vacío **también cuando la búsqueda no encontró nada**, así que una oferta ya
> aceptada seguía contando como pendiente y el siguiente «sí» repetía la misma búsqueda fallida.
> Desde el merge lo decide `product_recommendations.accepted_at` (migración `0056`), que además
> da la métrica de cuánta gente pide el catálogo cuando se le pregunta.

### Criterios de aceptación (slice 2)

- Tras un mensaje de consejo de pilar, se persiste una `product_recommendation` con ese pilar, esa
  consulta y `product_ids` vacío.
- Un `Confirmation` con una oferta pendiente reciente busca productos con el pilar/consulta
  guardados (no con el texto de confirmación) y responde con productos o el fallback.
- Un `Confirmation` sin oferta pendiente (ninguna, ya con productos, o con más de 1 hora) responde
  igual que antes: solo el `response_text`, sin buscar productos.
- Los tests de `tests/unit/test_message_use_cases.py` cubren el camino feliz y los casos de
  degradación (sin oferta, oferta ya consumida, oferta vieja).

## Criterios de aceptación (slice 1)

- Un mensaje con intención `Find product or service` (confianza > 0.5) produce **solo** mensajes de
  producto (o el fallback de "no encontrado"); no se envía `response_text` ni práctica/estudio.
- Un mensaje con intención de pilar (confianza > 0.5) produce **un único** mensaje de salida que
  combina el consejo y, si existe, la práctica con su estudio; ese mensaje termina con la pregunta
  de cierre sobre productos/servicios cercanos; no se ejecuta búsqueda de productos en el mismo
  turno.
- Si no hay práctica disponible para el pilar/consulta, el mensaje de consejo se envía solo, con la
  misma pregunta de cierre (degradación existente de `PracticeAdvisor`, sin romper el flujo).
- El comportamiento para confianza ≤ 0.5, otros intents (`Greeting`, `Health`, `Confirmation`,
  `Negation`, etc.) y la paginación "más" no cambia.
- Los tests existentes en `tests/unit/test_message_use_cases.py` y
  `tests/unit/test_practice_advisor.py` se actualizan/extienden y siguen en verde.

## Dependencias

- `PracticeAdvisor` y `format_practice` (`app/use_cases/messages/practices.py`) ya existentes.
- `IntentResult.intent` / `confidence` (`app/domain/models/intent.py`) ya existentes; no se cambia
  el esquema.

## Próxima evolución previsible (slice 2, `@future`)

- Recordar que el último turno fue una oferta de consejo (pilar + consulta) y, si el siguiente
  mensaje resuelve a `Confirmation`, disparar la búsqueda de productos de ese pilar sin que el
  usuario tenga que repetir la consulta.
