# Bitácora — Gemini devuelve datos extra después del JSON

## Slice 1 — 2026-10-20: leer solo el primer objeto JSON

**Objetivo:** que una respuesta de Gemini con contenido extra después del JSON no tumbe la
resolución de intención (visto en el log de producción: `Extra data: line 13 column 1 (char 1447)`).

**Decisiones y razonamiento:**

- `_parse_first_json_object` usa `json.JSONDecoder().raw_decode`, que devuelve el primer valor y
  dónde termina. Así no hace falta adivinar con regex dónde cierra el objeto.
- El sobrante se registra como `warning` (recortado a 500 caracteres) en vez de descartarse en
  silencio, para saber si conviene el `response_schema` del siguiente slice.
- Se mantiene el fallback al `StubIntentResolver` cuando no hay JSON parseable.

**Áreas tocadas:** `app/infrastructure/clients/gemini.py`, `tests/unit/test_gemini_resolver.py`
(nuevo), `docs/features/gemini-extra-json.md`, `README.md` (TODO de seguridad).

**Comandos y validación:**

- `uv run pytest tests/unit/test_gemini_resolver.py`: antes del fix, 2 fallidos y 1 aprobado, con
  el mismo `Extra data` de producción. Después del fix, 3 aprobados.
- `uv run pytest`: 207 aprobados.
- `uv run ruff check app tests scripts`: sin errores.
- `uv run ruff check app tests alembic scripts`: 5 errores **ya existentes** en
  `alembic/versions/2026_04_19_1424-b2e05c09c374_add_logo_url_to_seller.py`, que no toca este cambio.
- `uv run ruff format --check` sobre los archivos tocados: OK. Hay 18 archivos sin formatear que
  ya estaban así antes y no forman parte de este cambio.

**Desviaciones:** no hay `.feature`, porque es una regresión unitaria; el motivo está en el roadmap.

**Pendientes:**

- Revocar y rotar el token del bot de Telegram: quedó expuesto en los logs de producción porque
  `httpx` registra la URL completa, que incluye `/bot<token>/`. Está anotado en el TODO del README.
- Subir el logger `httpx` a `WARNING` para que el token no vuelva a salir en los logs.

**Despliegue (2026-10-20, aprobado por el usuario):**

- Antes de construir, `alembic current` coincidía con `heads` (`0063_2026_10_14`).
- La imagen `v0.1.97` se construyó con Cloud Build, porque Docker Desktop no estaba corriendo.
  Digest: `sha256:d6fb8f496f562e9d6edd25f14f1239dbab39c5e1f7a5a57da8988f0f18b62ac3`.
- Se añadió `.gcloudignore`: sin él se subían a Cloud Build los `.env.backend` y `.env.database`
  versionados.
- El primer `gcloud run deploy` falló por timeout de la sonda de arranque (revisión
  `whatsapp-bot-00105-4hp`): `uv` instalaba las dependencias de desarrollo al arrancar y la red
  iba lenta. El tráfico siguió en `whatsapp-bot-00104-lwr`. El reintento con la misma imagen
  funcionó: `whatsapp-bot-00106-sld` sirve el 100 %, con 22 variables de entorno (igual que
  antes) y `GET /` devolviendo 200.
- Se desplegó desde la rama `fix/gemini-extra-json`, todavía sin integrar en `main`.
- Punto de retorno: `whatsapp-bot-00104-lwr`.

### Recap

El bot vuelve a usar la respuesta de Gemini aunque el modelo agregue contenido después del JSON.

### Proximos pasos (opciones)

1. Desplegar esta rama y volver a probar en Telegram, revisando si aparece el `warning` del sobrante.
2. Añadir `response_schema` al `generate_content`.
3. Rotar el token de Telegram y silenciar los logs de `httpx`.
