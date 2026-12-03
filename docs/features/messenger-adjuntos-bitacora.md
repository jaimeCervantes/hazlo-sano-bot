# Bitácora — Messenger: imágenes, preguntas sin producto y búsqueda sin Gemini

## 2026-11-14 — Slices 1 y 2

### Objetivo

Que quien llega a Messenger desde una publicación reciba el producto del que habla, no otros ni un
«no encontré». Roadmap: `docs/features/messenger-adjuntos.md`. Escenarios:
`features/messenger_adjuntos.feature`.

### Diagnóstico (con datos reales, solo lectura)

- **2026-10-29, captura + «tiene disponible?»:** en `messages` solo existe el texto; la imagen nunca
  se guardó. En `ai_training_logs`, Gemini devolvió `search_terms = productos naturales, alimentos
  locales, suplementos básicos, accesorios bienestar`: términos inventados, de ahí Green Cleans.
- **2026-11-13, «vi tu publicación sobre pan de masa madre»:** no hay registro en
  `ai_training_logs`. En Cloud Run, `generateContent` y `batchEmbedContents` respondieron
  **402 RESOURCE_EXHAUSTED — prepayment credits are depleted**. Entró el resolvedor por palabras
  (`pan` → `Find product or service`), se buscó con la frase entera y el embedding fallido se
  sustituyó por un vector de ceros. En catálogo hay seis panes de masa madre disponibles y con
  embedding.
- Llamadas a Gemini desde el 2026-11-10: todas 402. La última respuesta buena fue el 2026-10-29.

### Decisiones

- **El parser entrega todos los eventos** (`parse_all`) y el endpoint agenda uno por uno. Las tareas
  de fondo de Starlette corren en orden, así que la imagen se atiende antes que su texto.
- **Imágenes por `context["image_urls"]`**, no por un parámetro nuevo de `IntentResolver.resolve`:
  el contexto ya es la bolsa de lo que acompaña al mensaje, y cambiar la firma del puerto obligaba a
  tocar todos los dobles de prueba sin ganar nada. Gemini descarga hasta 3 imágenes (≤ 5 MB, 10 s) y
  las manda tras el prompt; si una no baja, se sigue sin ella.
- **Reglas nuevas en `build_prompt`, no en la instrucción de sistema:** la viva está en la tabla
  `prompts` (compartida). Así viajan con el código y no hace falta escribir en la base.
- **`needs_product_name` tiene que ser exactamente `True`** para dejar de buscar: viene de un JSON
  generado.
- **El embedding fallido lanza `EmbeddingUnavailableError`** (puerto de dominio) en vez de devolver
  ceros. `ProductSearcher` lo atrapa y busca por palabras: `search_keywords` quita saludos,
  muletillas y referencias a la publicación; se reutiliza `search_by_text` del repositorio (una
  consulta por palabra) y se ordena por coincidencias, con el título valiendo el doble. Sin método
  nuevo en el puerto ni SQL nuevo. `PracticeAdvisor` ya atrapaba cualquier excepción del embedding.
- El mensaje entrante con imagen se guarda como tipo `image`, contenido `[imagen]` (si no trae
  texto) y las URLs en `metadata`.

### Archivos

- `app/domain/models/message.py` — `IncomingMessage.image_urls`.
- `app/domain/ports/services.py` — `EmbeddingUnavailableError`.
- `app/infrastructure/clients/parsers/facebook.py` — `parse_all`, imágenes, ecos fuera.
- `app/api/endpoints/facebook.py` — agenda todos los mensajes.
- `app/infrastructure/clients/gemini.py` — descarga y envío de imágenes.
- `app/infrastructure/clients/prompts/hazlo_sano.py` — reglas de imagen y de producto sin nombre.
- `app/infrastructure/clients/embeddings.py` — lanza en vez de ceros.
- `app/use_cases/messages/{orchestrator,session,search,keywords}.py`.
- Pruebas: `tests/bdd/step_defs/test_messenger_adjuntos.py`, `tests/unit/test_facebook_parser.py`,
  `tests/unit/test_gemini_images.py`, `tests/unit/test_search_keywords.py`,
  `tests/unit/test_keyword_search.py`. Marca `slice-2` en `pyproject.toml`.

### Validación

- `uv run pytest`: **227 pasan, 1 falla**. La falla es
  `tests/test_search_golden.py::test_the_legacy_catalogue_keeps_its_pre_migration_distances`, que
  compara contra la base viva y **ya fallaba en `main` antes de este cambio** (un producto del golden
  ya no aparece en el pool).
- `uv run ruff check` y `ruff format --check` limpios en los archivos tocados. El repositorio ya
  tenía 18 archivos sin formatear y 5 avisos de lint ajenos a este cambio.
- Prueba contra el catálogo real (solo lectura) de la búsqueda por palabras:
  - «Holaaa, vi tu publicación sobre pan de masa madre» → Pan de Masa Madre de Chocolate, con
    Semillas y Natural. Antes de pesar el título se colaba una miel cuya descripción decía «pan» y
    «madre».
  - «Hola buen día, disculpa tiene disponible?» → nada (no hay palabras con contenido).

### Desviaciones

- La aprobación de la hoja de ruta y los escenarios se tomó del «adelante» del usuario, que aprobó
  el mismo alcance un mensaje antes.

### Pendientes

- **Recargar el saldo de Gemini en AI Studio.** Sin eso, la imagen no se puede leer, no hay consejo
  de pilares y la búsqueda va por palabras.
- Sin desplegar ni hacer commit.

### Recap

Messenger ya no pierde las imágenes ni los mensajes agrupados; la captura llega a Gemini; «¿tiene
disponible?» sin producto se contesta con una pregunta; y con Gemini caído la búsqueda encuentra por
palabras en vez de decir que no hay.

### Proximos pasos (opciones)

1. Recargar el saldo y desplegar.
2. Combinar una imagen con el texto que llega justo después (hoy cada uno se contesta solo).
3. Avisar (log de severidad alta o alerta) cuando Gemini devuelva 402, para no enterarse por un
   cliente.
4. Atender los adjuntos `share` (publicación compartida con enlace) y referencias de anuncios.

## 2026-12-03 — Cierre: commits, integración y despliegue

### Objetivo

Sacar de la rama local lo que estaba hecho desde el 2026-11-14 y ponerlo en producción.

### Lo que se encontró antes de desplegar (solo lectura)

- **Gemini volvió a contestar:** 7 respuestas el 2026-11-18 entre las 07:13 y las 07:22 UTC con
  `gemini-3.1-flash-lite-preview`; antes, desde el 2026-11-10, todo era 402. El pendiente de recargar
  el saldo parece resuelto.
- **El código de la rama nunca había corrido en producción:** los 924 mensajes guardados son `TEXT`,
  ninguno `image`.
- **Desde el 2026-11-18 07:24 UTC no se guardó ningún mensaje**, ni de Messenger ni de Telegram. El
  único aviso que llegó fue un `POST /api/v1/facebook/webhook` el 2026-11-30 02:24 UTC, que se
  contestó con 200 sin guardar nada: con el parser viejo, una imagen o un aviso de lectura.
- `main` llevaba un arreglo sin desplegar (`79271de fix(gemini): ignorar lo que Gemini agrega
  después del JSON`), que sale en esta misma imagen.

### Commits

- `8b268cc fix(search): buscar por palabras cuando no hay embeddings` (slice 2).
- `ff546c7 fix(messenger): leer todos los mensajes del aviso y las imágenes adjuntas` (slice 1).
- Se ordenaron así para que cada uno pase solo: los escenarios BDD del slice 1 incluyen el del
  slice 2.
- `b608cad Merge branch 'fix/messenger-adjuntos'` en `main`, empujado a `origin`.

### Validación

- `uv run pytest`: **227 pasan, 1 falla**, la misma de siempre
  (`test_search_golden.py::test_the_legacy_catalogue_keeps_its_pre_migration_distances`). No importa
  código de la app: compara distancias con SQL directo contra la base viva.
- `ruff check` y `ruff format --check` limpios en los 16 archivos tocados.
- `alembic heads` = `alembic current` = `0065_2026_10_21`.

### Despliegue

- `gcloud meta list-files-for-upload`: 184 archivos, ningún `.env*`, `certs/` ni `.venv`.
- `gcloud builds submit`: `v0.1.98`, `sha256:13bcbe0ca41a773499a1c7f5e4455514db21653d706a6f164603e4b6e89eeadf`,
  1 min 27 s, `SUCCESS`.
- Revisión anterior (punto de retorno): `whatsapp-bot-00106-sld` con `v0.1.97`.
- `gcloud run deploy`: `whatsapp-bot-00107-jqq` con el 100 % del tráfico, al primer intento.
- Verificación: imagen `v0.1.98`, 22 variables de entorno (las mismas de antes), `GET /` → 200,
  «Application startup complete» y ningún registro de severidad `ERROR` o mayor.

### Señal de valor

Que la próxima captura de una publicación que llegue por Messenger se guarde como mensaje `image` y
el bot conteste con ese producto. Todavía no se tiene: no ha llegado ninguna desde el despliegue.

### Recap

Lo de Messenger está en producción desde el 2026-12-03 (`v0.1.98`): las imágenes y los mensajes
agrupados llegan, «¿tiene disponible?» sin producto se contesta con una pregunta, y sin embeddings la
búsqueda va por palabras.

### Próximos pasos (opciones)

1. Probar en Messenger desde una cuenta que no administre la página: una captura sola, «¿tiene
   disponible?» y «vi tu publicación sobre pan de masa madre».
2. Telegram: leer fotos y su `caption`, descargando con `getFile` sin guardar en la base el enlace,
   que lleva el token del bot.
3. WhatsApp: imágenes y todos los mensajes del aviso, cuando empiece a recibir mensajes.
4. Averiguar por qué no se guarda nada desde el 2026-11-18 si la gente sí escribió.
