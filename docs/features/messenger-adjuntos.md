# Messenger: imágenes, preguntas sin producto y búsqueda sin Gemini

> **Estado:** slices 1 y 2 implementados (2026-11-14) y desplegados el 2026-12-03 en `v0.1.98`
> (revisión `whatsapp-bot-00107-jqq`). Detalle en `messenger-adjuntos-bitacora.md`.

## Contexto

- **Problem:** la gente llega a Messenger desde una publicación y pregunta por un producto. El bot le
  contesta con otros productos o le dice que no hay. Dos casos reales:
  - 2026-10-29: una clienta mandó la captura de una publicación de pan de muerto y luego «Hola buen
    día, disculpa tiene disponible?». El parser de Facebook descarta todo mensaje sin texto, así que
    la imagen nunca llegó; con «¿tiene disponible?» a solas, Gemini inventó términos genéricos
    (`productos naturales, alimentos locales…`) y el bot mandó Green Cleans e inflados.
  - 2026-11-13: «Holaaa, vi tu publicación sobre pan de masa madre» → «No encontré productos…». Hay
    seis panes de masa madre disponibles y con embedding. Gemini respondió **402: se acabó el saldo
    prepagado** (también el de embeddings). El respaldo por palabras clave buscó con la frase entera
    y el embedding fallido se sustituyó por un vector de ceros, que no se parece a nada.
- **Savings:** ventas que hoy se pierden en el primer mensaje, y atender a mano cada conversación de
  Messenger que el bot contesta mal.
- **Why:** Messenger es justo por donde llega la gente desde las publicaciones de las tiendas; si el
  bot no entiende «esto que vi», el canal no sirve.

## Slice 1 — Messenger no pierde mensajes y las imágenes llegan al modelo

Alcance:

1. El parser de Facebook entrega **todos** los eventos del aviso (todas las `entry`, todos los
   `messaging`), no solo el primero. El endpoint agenda uno por uno, en orden.
2. Un mensaje con imagen (`attachments[].type == "image"`) ya no se descarta: viaja con
   `image_urls` y, si no trae texto, con texto vacío. Se guarda como mensaje de tipo `image`.
3. `IntentResolver.resolve` acepta `image_urls`. Gemini descarga cada imagen y la recibe junto al
   prompt, con la instrucción de identificar el producto que se ve y ponerlo en `search_terms`.
4. Si la persona pide un producto sin decir cuál («¿tiene disponible?») y ni la imagen ni la
   conversación lo identifican, el modelo marca `entities.needs_product_name = true` y el bot
   **pregunta cuál** en vez de buscar con términos inventados.

Las instrucciones nuevas van en la parte dinámica del prompt (`build_prompt`), no en la instrucción
de sistema: la viva está en la tabla `prompts` y cambiarla es escribir en la base compartida.

Criterios de aceptación:

- Un aviso con dos mensajes produce dos llamadas a `handle`, en orden.
- Un mensaje con solo una imagen llega al caso de uso con su URL y texto vacío, y el resolvedor la
  recibe.
- Con `needs_product_name`, el bot manda la pregunta del modelo y no busca productos.

## Slice 2 — Sin Gemini, buscar por palabras

Alcance:

1. `GeminiEmbeddingService` deja de devolver un vector de ceros cuando falla: lanza
   `EmbeddingUnavailableError` (dominio).
2. `ProductSearcher` atrapa ese error y busca por palabras: quita saludos y palabras vacías de la
   consulta y pide al repositorio las publicaciones disponibles cuyo título o contenido contengan
   más de esas palabras (`search_by_keywords`).

Criterio de aceptación: con el embedding caído, «Holaaa, vi tu publicación sobre pan de masa
madre» devuelve panes de masa madre.

## Fuera de alcance

- Recargar el saldo de Gemini (AI Studio): lo hace el dueño de la cuenta.
- Combinar una imagen con el texto que llega minutos después: cada mensaje se contesta solo; la
  conversación previa ya viaja en `last_messages`.
- Otros adjuntos (audio, video, `share` de publicaciones con URL).
