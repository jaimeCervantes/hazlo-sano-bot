# Telegram: fotos y álbumes como en Messenger

> **Estado:** los tres slices implementados en `feat/telegram-imagenes`, sin commit ni despliegue
> (2026-12-03). Escenarios en `features/telegram_imagenes.feature`; bitácora en
> `telegram-imagenes-bitacora.md`.

## Contexto

- **Problem:** el parser de Telegram descarta todo mensaje sin `text`. Una foto sola, una foto con
  «¿tienes este?» escrito junto a ella, o un álbum no reciben respuesta: ni la imagen ni lo escrito
  llegan al bot. Messenger ya las lee desde `v0.1.98` (2026-12-03).
- **Savings:** no perder a quien pregunta con una foto, y no tener que contestarle a mano.
- **Why:** que los canales del bot entiendan lo mismo. En palabras del usuario: «si Messenger ya
  lee el álbum, que Telegram también lo haga».

**Uso real al escribir** (solo lectura, 2026-12-03): 7 personas escribieron por Telegram desde
marzo. Dos cuentas suman 254 y 75 mensajes; las otras cinco, de 1 a 3 cada una. No se sabe cuántas
fotos se perdieron: el parser las descarta sin dejar rastro.

## Cómo llegan las fotos a Telegram

- `message.photo` es la lista de tamaños de **una** foto, de menor a mayor. Lo escrito junto a ella
  viene en `caption`, no en `text`.
- No llega un enlace. Se pide con `getFile(file_id)`, que devuelve un `file_path`, y la foto se baja
  de `https://api.telegram.org/file/bot<TOKEN>/<file_path>`. **Ese enlace lleva el token del bot**:
  no puede acabar en `messages.metadata`, en el contexto que `SessionResolver` escribe en los
  registros (`"Context: %s"`), ni en el texto de un `httpx.HTTPError`, que incluye la URL.
- El token **ya** aparece hoy en los registros: `httpx` anota cada petición en `INFO`, y las de
  Telegram llevan el token en la ruta (pendiente de seguridad del README). Bajar fotos sumaría más
  líneas así, por eso este roadmap lo cierra en el slice 2.
- Un álbum son N mensajes con el mismo `media_group_id`, en avisos separados que llegan seguidos.
  Telegram pone el texto en una sola de las fotos, normalmente la primera.
- Messenger es distinto: varias fotos juntas llegan en **un** mensaje con varios `attachments` y
  enlaces públicos del CDN. Por eso allí el álbum ya recibe una sola respuesta.

## El molde común (slice 2)

- `IncomingMessage.image_urls` pasa a `image_refs`: referencias del canal, sin secretos. En
  Messenger es la URL del CDN; en Telegram, el `file_id`. Eso es lo que se guarda y se registra.
- Puerto de dominio `ImageFetcher`: dada una referencia, devuelve los bytes y el tipo de la imagen,
  o nada si no se pudo bajar. Dos implementaciones: la de Messenger, que es el GET de hoy movido
  desde `gemini.py`, y la de Telegram, que hace `getFile` y la descarga con el token sin escribir
  la URL en ningún registro.
- Cada canal ya arma su propio `IntentResolver` en `app/api/dependencies.py`; ahí recibe su
  `ImageFetcher`. `GeminiIntentResolver` deja de saber de URLs: le pide los bytes al suyo. Los
  límites no cambian (3 imágenes, 5 MB, 10 s).

## Rebanadas

### Slice 1 — Lo que se escribe junto a una foto se contesta

**Alcance.** El parser de Telegram toma `caption` cuando no hay `text`. Un álbum con texto recibe
una sola respuesta sin más trabajo, porque Telegram pone el texto en una sola foto. Una foto sin
texto sigue sin respuesta hasta el slice 2.

**Criterios de aceptación.**

1. Una foto con texto llega al caso de uso con ese texto, y el bot contesta.
2. Un álbum de 3 fotos con texto en la primera produce una sola respuesta.
3. Una foto sin texto no produce respuesta. *(Lo reemplazó el slice 2: ahora sí se atiende.)*

**Tamaño.** Unas líneas en el parser y sus pruebas.

### Slice 2 — La foto llega a Gemini, en el mismo molde que Messenger

**Alcance.** «El molde común». Una foto de Telegram, con o sin texto, llega a Gemini y se contesta
como en Messenger: identifica el producto o pregunta cuál. El logger de `httpx` sube a `WARNING`.
Para no contestar una vez por foto, las fotos de un álbum **sin** texto se siguen ignorando hasta
el slice 3; la que trae el texto lleva su imagen.

**Criterios de aceptación.**

1. Una foto sin texto llega al modelo como imagen.
2. El token no aparece en lo guardado ni en los registros: la prueba usa un token falso y lo busca
   en la metadata del mensaje y en los registros capturados.
3. Si la descarga falla, se contesta sin la imagen, como ya hace Messenger.
4. Messenger sigue pasando todas sus pruebas.

**Tamaño estimado.** ~150 líneas de producción.

### Slice 3 — El álbum completo, una sola respuesta

**Alcance.** Cuando llega la primera foto con `media_group_id`, se espera unos 2 segundos a las
demás del mismo álbum y se atiende una sola vez, con todas sus imágenes (Gemini mira hasta 3) y el
texto que traiga cualquiera de ellas.

**Deuda con nombre.** La espera vive en la memoria del proceso. Si Cloud Run reparte las fotos de
un álbum entre dos instancias, se contestaría dos veces. Con el tráfico de hoy hay una sola
instancia y no pasa; si pasa, la espera se mueve a la base. Al escribir, el servicio tiene
`maxScale: 12` y `containerConcurrency: 100`, y un solo proceso de uvicorn por instancia.

**Decidido.** 2 segundos de espera. Una foto que llega después de que el álbum se contestó se
descarta con un aviso en el registro, para no contestar dos veces; el álbum se recuerda 60 s.

## Fuera de alcance

- WhatsApp: no tiene mensajes registrados.
- Imágenes enviadas como archivo (`document` con tipo de imagen), stickers y videos.
- Rotar el token de Telegram: es otra tarea. Este roadmap solo evita que siga apareciendo en los
  registros.
