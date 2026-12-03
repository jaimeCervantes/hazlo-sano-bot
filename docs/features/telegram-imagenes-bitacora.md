# Bitácora — Telegram: fotos y álbumes como en Messenger

Roadmap: `docs/features/telegram-imagenes.md`. Escenarios: `features/telegram_imagenes.feature`.
Rama: `feat/telegram-imagenes`.

## 2026-12-03 — Slice 1: lo que se escribe junto a una foto se contesta

### Objetivo

Que una foto o un álbum con texto dejen de ignorarse en Telegram.

### Decisiones

- **`text or caption`, y nada más.** Telegram manda lo escrito junto a una foto en `caption`, y el
  parser solo miraba `text`. Con eso basta para el álbum: Telegram pone el texto en una sola de sus
  fotos, así que se atiende una vez y las demás, sin texto, se ignoran como antes.
- **La foto sin texto sigue sin atenderse** hasta el slice 2, a propósito: contestarla sin poder ver
  la imagen sería pedir el nombre del producto una vez por cada foto de un álbum.
- **Los escenarios entran por el webhook de verdad**, con un POST por foto, porque lo que se prueba
  es qué llega al caso de uso desde los avisos. Para el álbum eso importa: son tres avisos.

### Archivos

- `app/infrastructure/clients/parsers/telegram.py` — `caption` cuando no hay `text`.
- `tests/bdd/step_defs/test_telegram_imagenes.py` — los tres escenarios `@slice-1`.
- `tests/unit/test_telegram_parser.py` — la foto con texto.

### Validación

- Rojo antes del cambio: 3 fallaban por la razón esperada (el caso de uso no recibía nada); la foto
  sin texto ya pasaba.
- `uv run pytest`: **231 pasan, 1 falla**, la misma de antes
  (`test_search_golden.py::test_the_legacy_catalogue_keeps_its_pre_migration_distances`, que compara
  contra la base viva y no importa código de la app).
- `ruff check` y `ruff format --check` limpios en los archivos tocados. Los 5 avisos de
  `ruff check` en el repositorio son de una migración de abril (`b2e05c09c374`).

### Deuda técnica

Ninguna nueva.

### Señal de valor

Que una foto con texto que llegue por Telegram aparezca en `messages` con ese texto y su respuesta.
No se tiene: no se ha desplegado.

### Recap

Telegram atiende el texto que viene con una foto, y un álbum con texto recibe una sola respuesta. La
imagen todavía no llega al modelo.

### Próximos pasos (opciones)

1. Slice 2: que la foto llegue a Gemini, en el mismo molde que Messenger.
2. Desplegar solo este slice si se quiere algo ya (necesita commit y que el usuario lo pida).

## 2026-12-03 — Slice 2: la foto llega a Gemini, en el mismo molde que Messenger

### Objetivo

Que una foto de Telegram, con o sin texto, llegue al modelo como en Messenger, sin que el token del
bot quede guardado ni en los registros.

### Decisiones

- **`image_urls` pasó a `image_refs`.** Lo que viaja en el mensaje, se guarda en `metadata` y se
  registra en `"Context: %s"` es la referencia del canal: la URL del CDN en Messenger, el `file_id`
  en Telegram. Los mensajes de Messenger guardados desde `v0.1.98` tienen `metadata.image_urls`;
  nada lee esa llave, así que no se migra.
- **Puerto `ImageFetcher` y un descargador por canal** (`app/infrastructure/clients/images.py`).
  `HttpImageFetcher` es el GET que vivía en `gemini.py`. `TelegramImageFetcher` pide `getFile` y
  baja el archivo; sus registros llevan el `file_id`, el tipo de error y el código HTTP, nunca la
  URL ni el texto de un `httpx.HTTPError`. Cada canal recibe el suyo en `dependencies.py`;
  WhatsApp, ninguno, porque su parser todavía no lee imágenes.
- **Las reglas del prompt que dependen del código salieron a `prompts/rules.py`.** Telegram arma su
  propio prompt y no tenía ni la regla de la imagen adjunta ni la de preguntar por el producto
  cuando no se nombra. Sin ellas la foto habría llegado al modelo sin decirle qué hacer con ella.
- **`httpx` y `httpcore` a `WARNING`** en `app/main.py`: cierra el pendiente de seguridad del
  README. Las fallas de red las sigue registrando quien hace la petición.
- **Telegram sirve los archivos como `application/octet-stream`.** Las fotos de `message.photo`
  siempre son JPEG; el tipo se toma de la extensión de la ruta o, sin ella, `image/jpeg`.
- **Una respuesta rota de `getFile` cuenta como descarga fallida.** Antes de la revisión, el
  `ValueError` del JSON roto habría tumbado la consulta entera a Gemini hacia las palabras clave,
  con un «Gemini resolution failed» engañoso en el registro.
- **Las fotos de un álbum sin texto se siguen ignorando** hasta el slice 3; la que trae el texto
  lleva su imagen.

### Archivos

- `app/domain/ports/services.py` — puerto `ImageFetcher`.
- `app/infrastructure/clients/images.py` — `HttpImageFetcher` y `TelegramImageFetcher` (nuevo).
- `app/infrastructure/clients/gemini.py` — pide los bytes a su descargador; avisa si un canal manda
  imágenes sin tener uno.
- `app/infrastructure/clients/prompts/rules.py` (nuevo), `hazlo_sano.py`, `telegram.py`.
- `app/infrastructure/clients/parsers/telegram.py` — `file_id` del tamaño mayor.
- `app/api/dependencies.py`, `app/main.py`.
- Renombre en `message.py`, `parsers/facebook.py`, `orchestrator.py`, `session.py`.
- Pruebas: `tests/bdd/step_defs/test_telegram_imagenes.py` (ahora recorre la tubería real: webhook,
  parser, caso de uso, Gemini con su descargador y la API de Telegram en un `httpx.MockTransport`),
  `tests/unit/test_image_fetchers.py`, `tests/unit/test_channel_image_fetchers.py`,
  `tests/unit/test_telegram_parser.py`, `tests/unit/test_gemini_images.py`, y el renombre en las de
  Messenger.

### Validación

- Rojo antes de cada cambio, por la razón esperada (módulo inexistente, parser sin `image_refs`,
  token en el registro de `httpx`, JSON roto sin atrapar).
- **Mutaciones:** sin la línea de `httpx` en `main.py`, el escenario del token falla; sin el
  descargador de Messenger en `dependencies.py`, falla su prueba de cableado.
- `uv run pytest`: **252 pasan, 1 falla**, la misma de siempre (`test_search_golden.py`, contra la
  base viva).
- `ruff check` y `ruff format --check` limpios en los 22 archivos tocados.
- Tamaño: unas 130 líneas netas de producción.

### Revisiones

- **Fallas silenciosas:** el JSON roto de `getFile` (corregido arriba). Las descargas fallidas
  devuelven `None` a propósito, para contestar sin la imagen, y siempre dejan un aviso con su causa.
  Un canal que manda imágenes sin descargador también deja aviso.
- **Cobertura:** cada escenario del slice tiene su prueba, y las dos promesas que no se ven desde
  fuera tienen mutación: el token fuera de los registros y el cableado por canal.

### Deuda técnica

- El prompt le dice al modelo «1 image(s) attached» aunque la descarga haya fallado. Ya pasaba en
  Messenger; el modelo recibe el texto y contesta igual.

### Señal de valor

Que una foto sin texto que llegue por Telegram tenga respuesta con productos en `messages`, y que
los registros de Cloud Run dejen de mostrar `api.telegram.org/bot…`. No se tiene: no se ha
desplegado.

### Recap

Telegram ve las fotos como Messenger: la imagen llega al modelo, con o sin texto, y el token no se
escribe en ningún lado. Las fotos de un álbum sin texto todavía se ignoran.

### Próximos pasos (opciones)

1. Slice 3: juntar el álbum en una sola respuesta.
2. Al desplegar, marcar como hecho el pendiente de seguridad del README.

## 2026-12-03 — Slice 3: el álbum completo, una sola respuesta

### Objetivo

Que un álbum de Telegram, con o sin texto, reciba una sola respuesta que mire todas sus fotos.

### Decisiones

- **`IncomingMessage.album_id`**, un nombre que sirve para cualquier canal. El parser ya no ignora
  las fotos de un álbum sin texto: las marca con su `media_group_id`.
- **`AlbumCollector`** (`app/use_cases/messages/albums.py`). La primera foto que llega espera 2 s;
  las que llegan durante la espera se suman a la suya y su tarea termina sin atender nada. Al
  terminar la espera se arma un solo mensaje:
  - las fotos van ordenadas por `message_id` como número;
  - el texto es el de cualquiera de ellas;
  - el id del mensaje es el de la primera foto.
- **La clave del álbum lleva canal, persona y `media_group_id`**, porque Telegram no promete que el
  `media_group_id` sea único entre chats.
- **Una foto rezagada se descarta, con un aviso en el registro.** El álbum se recuerda 60 s después
  de contestarlo. Contestar dos veces rompería justo lo que este slice promete.
- **Una sola espera por proceso** (`dependencies.get_telegram_albums`). Revisado antes de decidir:
  el contenedor corre un solo proceso de uvicorn.
- **La espera corre en la tarea de fondo, no antes de responder 200.** Si el endpoint retuviera la
  respuesta, las demás fotos podrían no llegar hasta que respondiera, y no habría nada que juntar.
- **CPU de Cloud Run.** El servicio tiene `cpu-throttling: true`, así que fuera de una petición casi
  no hay CPU. El bot ya atiende así cada mensaje, después de responder 200. Una espera de 2 s es un
  temporizador y no gasta CPU, así que el álbum no empeora esa situación.

### Archivos

- `app/use_cases/messages/albums.py` (nuevo).
- `app/api/endpoints/telegram.py` — las fotos con `album_id` pasan por la espera.
- `app/api/dependencies.py`, `app/domain/models/message.py`,
  `app/infrastructure/clients/parsers/telegram.py`.
- Pruebas:
  - `tests/unit/test_albums.py` (nuevo).
  - `tests/bdd/step_defs/test_telegram_imagenes.py`: las fotos de un álbum se mandan en POST
    paralelos por `httpx.ASGITransport`, como las manda Telegram, y cada foto trae bytes distintos
    para saber cuáles llegan al modelo.
  - `tests/unit/test_telegram_parser.py`.
- `pyproject.toml`: marca `slice-3`.
- `features/telegram_imagenes.feature`: se agregó «El texto del álbum cuenta aunque no venga en la
  primera foto», porque el roadmap promete el texto de cualquiera de ellas.

### Validación

- Rojo antes del cambio: el módulo no existía, y el parser ignoraba las fotos de un álbum sin texto.
- **Mutación:** si el endpoint deja de pasar las fotos por la espera, fallan los tres escenarios de
  álbum.
- `uv run pytest`: **259 pasan, 1 falla**, la misma de siempre (`test_search_golden.py`, contra la
  base viva).
- `ruff check` y `ruff format --check` limpios en los archivos tocados.
- Tamaño: unas 100 líneas de producción.

### Revisiones

- **Fallas silenciosas:** descartar una foto rezagada es a propósito y deja aviso. Si la atención
  del álbum falla, falla igual que la de cualquier mensaje: la excepción sale de la tarea de fondo.
  Si el proceso se apaga a media espera, ese álbum se pierde; solo pasa al reiniciar.
- **Cobertura:**
  - Cada escenario del slice tiene su prueba de punta a punta.
  - Las reglas que no se ven desde fuera tienen prueba unitaria: el orden, los álbumes que no se
    mezclan, la foto rezagada y el mensaje sin álbum que pasa intacto.

### Deuda técnica

- **La espera vive en memoria** (deuda con nombre del roadmap). Si Cloud Run reparte un álbum entre
  dos instancias, cada una contesta su parte. Lo más probable es que pase en un arranque en frío,
  cuando llegan varias peticiones juntas. Si se ve en `messages`, la espera se mueve a la base.

### Señal de valor

Que un álbum que llegue por Telegram tenga una sola respuesta en `messages`, con
`metadata.image_refs` de todas sus fotos. No se tiene: no se ha desplegado.

### Recap

Telegram atiende fotos y álbumes como Messenger:
- una foto, con o sin texto, llega al modelo;
- un álbum recibe una sola respuesta que mira sus fotos (hasta 3);
- el token del bot ya no se escribe en los registros.

### Próximos pasos (opciones)

1. Commit y despliegue, cuando el usuario lo pida. Al desplegar, marcar como hecho el pendiente de
   seguridad del README y actualizar la versión de la imagen.
2. Probar en Telegram: una foto sola, una foto con texto y un álbum de 3.
3. Considerar rotar el token de Telegram: ya salió en registros anteriores a este cambio.

## 2026-12-03 — Cierre: desplegado en `v0.1.99`

- Commits en `main`: `156695d fix(logging)` y `2c68c0d feat(telegram)`.
- Imagen `v0.1.99` construida en Cloud Build, digest
  `sha256:6e9cd590ebe7a0c78fa1a762b41a1ed2c9d27c4f00a7866af8e78e8481c0238c`.
- Revisión `whatsapp-bot-00108-xzb` con el 100 % del tráfico, las mismas 22 variables, HTTP 200,
  arranque completo y cero errores en sus registros.
- Volver atrás:
  `gcloud run services update-traffic whatsapp-bot --region northamerica-south1 --to-revisions whatsapp-bot-00107-jqq=100`.
- README: versión `v0.1.99` y marcado como hecho el pendiente de `httpx`. Sigue abierto el de
  revocar el token, que se expuso en los registros del 2026-10-20.

**Señal de valor pendiente:** probar en Telegram una foto sola, una foto con texto y un álbum de
3, y revisar en `messages` que cada uno tenga una sola respuesta y `metadata.image_refs`.
