# Technical diagram

```
┌──────────────────────────┐
│        CLIENTE           │
│   WhatsApp (usuario)     │
└─────────────┬────────────┘
              │
              │ Mensaje texto / botón
              ▼
┌──────────────────────────┐
│   WHATSAPP CLOUD API     │
│        (Meta)            │
└─────────────┬────────────┘
              │ Webhook POST
              ▼
┌──────────────────────────────────────────┐
│ Channel Webhook (WhatsApp/Instagram/...) │
│ (FastApi API Routes)                     │
│                                          │
│ - Handles platform-specific verification │
│ - Parsers payload via PayloadParser      │
│ - Extracts generic IncomingMessage       │
└─────────────┬────────────────────────────┘
              │
              ▼
┌──────────────────────────────────────────┐
│ CONVERSATION STATE MANAGER               │
│ (PostgreSQL)                             │
│                                          │
│ - Estado actual del usuario              │
│ - Pedido en progreso                     │
│ - Última intención                       │
│ - Nivel automatización                   │
└─────────────┬────────────────────────────┘
              │
              ▼
┌──────────────────────────────────────────┐
│ INTENT ROUTER (GenAI / Gemini)           │
│                                          │
│ Decide:                                  │
│ - pedido_comida                          │
│ - ver_menu                               │
│ - estado_pedido                          │
│ - salud / hábitos                        │
│ - humano                                 │
└─────────────┬────────────────────────────┘
              │
      ┌───────┴────────┐
      │                │
      ▼                ▼
┌───────────────┐   ┌──────────────────────────┐
│ LÓGICA FIJA   │   │   ESTRATEGIA PROMPT       │
│ (sin IA)      │   │ (HazloSanoPromptProvider) │
│               │   │                           │
│ - Menú        │   │ - Texto persuasivo        │
│ - Precios     │   │ - Salud / hábitos         │
│ - Stock       │   │ - CTA emocional           │
│ - Cantidades  │   │ - Sugerencia producto     │
└───────┬───────┘   └─────────────┬────────────┘
        │                          │
        └──────────┬───────────────┘
                   ▼
┌──────────────────────────────────────────┐
│ USE CASES (MessageUseCases)              │
│                                          │
│ Channel-Agnostic Logic:                  │
│ - messaging_service.send_message         │
│ - repositories.get_by_external_id        │
│ - AI Intent Resolution                   │
│ - Semantic Search (pgvector embeddings)  │
│ - messaging_service.send_product_message │
└──────────────────────────────────────────┘
              │
              ▼
┌──────────────────────────┐
│   WHATSAPP CLOUD API     │
└─────────────┬────────────┘
              │
              ▼
┌──────────────────────────┐
│        CLIENTE           │
│   Mensaje recibido       │
└──────────────────────────┘
```

## Order Flow example (zoom específico)

```
Usuario: "Quiero un bowl"

→ Intent Router: Order food
→ Estado: ordering
→ Backend responde con AI: "¿Te gustaría agregar un Jugo Verde?"
→ Semantic Search: Encuentra el "Jugo Verde Detox" (similitud > 0.7)
→ Backend responde con Rich Media:
  [Imagen] *Jugo Verde Detox*
  Descripción + $65.00
  👉 Más detalles: http://tienda...
→ Backend confirma dirección
→ Backend confirma pago
→ Backend guarda pedido
→ Backend responde:
  "Pedido confirmado 🌱"
```

## Separation of concerns

- **WhatsApp** → solo transporta mensajes
- **Router** → decide el camino
- **Modelo** → lenguaje, emoción, persuasión
- **Backend** → reglas, pedidos, dinero
- **Estado** → memoria (sin alucinaciones)

## Rules of thumb

El modelo **NO**:

- decide precios
- confirma pedidos
- maneja pagos
- cambia estados

El modelo **SÍ**:

- explica
- motiva
- acompaña
- humaniza

## First simplified version

Usuario escribe algo
↓
Sistema identifica estado de la conversación
↓
Muestra opciones válidas
↓
Usuario elige (número o botón)
↓
Sistema# Architecture: Clean Architecture

The project follows Clean Architecture principles to ensure modularity, maintainability, and testability.

## Project Structure

```text
backend/
├── app/
│   ├── api/                # Application Layer (FastAPI)
│   │   ├── dependencies.py # DI Container
│   │   └── endpoints/      # API Routes
│   ├── domain/             # Domain Layer (Pure Logic)
│   │   ├── models/         # Entities
│   │   └── ports/          # Repository/Service Interfaces
│   ├── infrastructure/     # Infrastructure Layer (External)
│   │   ├── clients/        # WhatsApp, Gemini Clients
│   │   └── db/             # Persistence
│   ├── use_cases/          # Use Case Layer (Orchestration)
│   └── core/               # Configuration & Security
├── alembic/                # Database Migrations
├── tests/                  # Automated Tests (Unit, BDD, Integration)
└── main.py                 # App Entry Point
```

## Core Layers

1. **Domain Layer**: Contains pure Python data models and interfaces (ports). No dependencies on external libraries or databases.
2. **Infrastructure Layer**: Concrete implementations of external services and repositories. Handles database persistence and API calls to third-party services.
3. **Use Case Layer**: Orchestrates business logic, coordinating between repositories and services to fulfill a specific user intent.
4. **Application Layer**: FastAPI endpoints and dependency injection system.

## Prompt Strategy Pattern

To support multiple platforms (WhatsApp, Messenger, Instagram) and different client requirements, prompt construction is decoupled from the AI model logic:

- **`PromptProvider` Interface**: Defines the contract for building prompts.
- **`HazloSanoPromptProvider`**: Concrete implementation for the core WhatsApp business logic.
- **Strategy Selection**: Controlled via Dependency Injection in `app/api/dependencies.py`.

## Extensibility

This architecture is designed for growth:

- **New Channels**: To add Instagram DM or Messenger, implement an `IncomingMessage` parser in `app/infrastructure/clients/parsers/` and a new `MessagingService` client. The `MessageUseCases` remain platform-agnostic.
- **New AI Models**: To swap Gemini for another LLM, implement the `IntentResolver` port.
- **New Business Rules**: Add them to `app/use_cases/` without affecting infra or API layers.

## Multi-Platform Persistence

The database schema is designed to be platform-neutral:

- **`User.external_id`**: Stores the unique identifier for the user (e.g., phone number for WhatsApp, user ID for Instagram).
- **`Message.external_message_id`**: Stores the platform-specific message ID for deduplication.
- **`Message.channel`**: Tracks which platform the message originated from (WhatsApp, Instagram, etc.).

## AI Interaction Logging

Interactions with the AI are logged in the `ai_training_logs` table. This data is valuable for:

- Monitoring AI performance and accuracy.
- Collecting high-quality samples for future model fine-tuning.
- Manual review of AI responses to provide corrected examples.

# Communication model between layers

```json
{
  "intent": "Order food | See menu | Sleep and rest | Order status | Human",
  "message": "Texto final para el usuario",
  "confidence": 0.0,
  "actions": [
    {
      "type": "ask_quantity | suggest_item | confirm_order | log_habit | handoff",
      "payload": {}
    }
  ],
  "metadata": {
    "tone": "calm | motivational | celebratory",
    "health_pillar": "alimentacion | sueño | ejercicio | mente | none"
  }
}
```

# Example of payload sent to a webhook of a message sent by WhatsApp

```json
{
  "object": "whatsapp_business_account",
  "entry": [
    {
      "id": "123456789",
      "changes": [
        {
          "value": {
            "messaging_product": "whatsapp",
            "contacts": [
              { "profile": { "name": "Test User" }, "wa_id": "16505551234" }
            ],
            "messages": [
              {
                "from": "16505551234",
                "id": "wamid.abc123",
                "timestamp": "1749416383",
                "type": "text",
                "text": { "body": "Hola!" }
              }
            ]
          },
          "field": "messages"
        }
      ]
    }
  ]
}
```

# Migrations with alembic

```bash
alembic revision --autogenerate -m "Initial tables"
alembic upgrade head
```

### Example:

```
infra/db/models/                      base de datos
┌─────────────────────┐            ┌─────────────────────┐
│ class User(Base)    │            │                     │
│ class Message(Base) │            │   (vacía)           │
│ class Order(Base)   │            │                     │
└─────────────────────┘            └─────────────────────┘
         │                                    │
         ▼                                    │
  alembic revision --autogenerate             │
  (genera el archivo de migración)            │
         │                                    │
         ▼                                    │
  d8055fb701f9_initial_tables.py              │
  (instrucciones: CREATE TABLE...)            │
         │                                    │
         ▼                                    ▼
  alembic upgrade head  ──────────────►  Tablas creadas ✅
                                         users, messages, orders
```

## Other useful Alembic commands

```bash
alembic current                             -> Muestra la migración actual aplicada
alembic upgrade head                        -> Aplica todas las migraciones pendientes
alembic downgrade -1                        -> Revierte la última migración (borra tablas/columnas)
alembic history                             -> Muestra el historial completo de migraciones
alembic revision --autogenerate -m "add X"  -> Genera una nueva migración detectando cambios en los modelos
```

# Docker

# Build the image

```bash
docker build -t hazlosano:dev .
```

# Run the container, remember port is host:container

```bash
docker run --name bot -p 8000:8080 --env-file .env hazlosano:dev
```

## Local Development (with Hot Reload)

This setup includes a local PostgreSQL database and enables hot reloading for the backend.

```bash
# Start the development environment (Backend + DB)
docker-compose up

# To rebuild the images
docker-compose up --build

# cargar variables de entorno para interpolación
docker compose --env-file .env.database --env-file .env.backend up -d

# Run migrations, you can open a new terminal and run:
docker-compose exec backend alembic upgrade head

# Seed the database with products and generate semantic embeddings:
# (Update scripts/seed_products.py or provide a CSV file with your products)

# Use default hardcoded products:
docker-compose exec backend python -m scripts.seed_products

# Or upload your products from a CSV file (e.g., from the scripts folder):
# Check scripts/template_products.csv for the required column format.
docker-compose exec backend python -m scripts.seed_products --csv scripts/template_products.csv
```

# Production Build y Despliegue

Procedimiento completo para publicar una versión nueva del bot. Los comandos son de **PowerShell**
en Windows, que es donde se hace hoy.

Datos fijos:

| | |
| --- | --- |
| Registro | `northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp` |
| Servicio de Cloud Run | `whatsapp-bot` |
| Región | `northamerica-south1` |
| URL | https://whatsapp-bot-962754935342.northamerica-south1.run.app |

## 0. Antes de construir

Construye desde `main` actualizado (`git switch main; git pull`). Si despliegas una rama sin
integrar, el próximo despliegue desde `main` borra ese cambio de producción sin que nadie lo note.

```powershell
# La suite en verde
uv run pytest

# La base y el código tienen que coincidir: `current` debe devolver lo mismo que `heads`.
# Si `current` falla con "Can't locate revision identified by ...", tu checkout va por detrás
# de la base: haz `git pull` antes de seguir.
uv run alembic heads
uv run alembic current
```

> **Si hay migraciones sin aplicar, aplícalas ANTES de desplegar la imagen.** Al revés, el código
> nuevo escribiría en columnas que todavía no existen. Y ojo: `alembic upgrade head` apunta a la
> `DATABASE_URL` del `.env`, que hoy es la Supabase compartida — no hay un comando aparte para
> producción. Ver la sección de migraciones.

Si el cambio depende de una instrucción de sistema, acuérdate de que **la que manda es la fila de
la tabla `prompts`**, no el texto por defecto del código. El nombre de la fila que se usa sale de
`TELEGRAM_SYSTEM_INSTRUCTIONS_NAME` / `WHATSAPP_SYSTEM_INSTRUCTIONS_NAME`.

## 1. Construir la imagen

Elige la versión nueva (incrementa la última, mira la que hay en este README) y constrúyela:

```powershell
$env:IMAGE_TAG="v0.1.99"; docker-compose -f docker-compose.prod.yml build
```

## 2. Revisar la imagen antes de subirla

El `Dockerfile` hace `COPY . .`, así que conviene comprobar qué entró. Una imagen con secretos
publicada en un registro no se deshace con un borrado.

```powershell
$IMG = "northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG"

# No debe haber .env ni certs/ (el .dockerignore los excluye; esto lo confirma)
docker run --rm --entrypoint sh $IMG -c 'ls -a /app | grep -iE "^\.env|^certs" || echo OK-sin-secretos'

# Y el código que esperas sí debe estar
docker run --rm --entrypoint sh $IMG -c 'git log 2>/dev/null; ls app/use_cases/messages/'
```

## 3. Subir al Artifact Registry

```powershell
docker push northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG

# Confirmar que llegó (consulta remota, no lee tu caché local)
docker buildx imagetools inspect northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG
```

## 4. Anotar la revisión actual, por si hay que volver

```powershell
gcloud run services describe whatsapp-bot --region northamerica-south1 `
  --format="value(status.latestReadyRevisionName)"
```

Guarda ese nombre (algo como `whatsapp-bot-00102-26f`). Es tu punto de retorno.

## 5. Desplegar

```powershell
gcloud run deploy whatsapp-bot `
  --image northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG `
  --region northamerica-south1 `
  --platform managed
```

Sin banderas de entorno, **las variables ya configuradas se conservan**. Solo si añades una
variable *nueva* hay que pasarla:

```powershell
gcloud run deploy whatsapp-bot `
  --image northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG `
  --region northamerica-south1 `
  --platform managed `
  --update-env-vars MI_VARIABLE_NUEVA="valor"
```

**Si falla con `Container failed to become healthy. Startup probes timed out`**, producción no se
entera: Cloud Run deja el 100 % del tráfico en la revisión anterior, y la nueva queda con
`READY=False`. Lee los logs de esa revisión (comando del paso 6):

- Si se ve un `ImportError`, un `Traceback` o una variable de entorno que falta, es un error real.
  Corrígelo y construye otra versión.
- Si solo se ve `Downloading ...` / `Installed N packages` y luego nada, fue un arranque lento.
  Pasó el 2026-10-20 con `v0.1.97`: el reintento con la misma imagen arrancó en 6 s. Repite el
  `gcloud run deploy` tal cual, una vez.

```powershell
gcloud run revisions list --service whatsapp-bot --region northamerica-south1 --limit 3 `
  --format="table(name,ready,image)"
```

## 6. Verificar

```powershell
# Imagen, revisión servida y cuántas variables quedaron (deben seguir siendo las mismas de antes)
gcloud run services describe whatsapp-bot --region northamerica-south1 `
  --format="value(spec.template.spec.containers[0].image, status.latestReadyRevisionName)"

gcloud run services describe whatsapp-bot --region northamerica-south1 `
  --format="value(spec.template.spec.containers[0].env.len())"

# Que responda
curl.exe -s -o NUL -w "%{http_code}`n" https://whatsapp-bot-962754935342.northamerica-south1.run.app/

# Logs de arranque de la revisión nueva: busca "Application startup complete" y cero ERROR
$rev = "whatsapp-bot-00103-c52"   # la que acabas de desplegar
gcloud logging read "resource.type=`"cloud_run_revision`" AND resource.labels.service_name=`"whatsapp-bot`" AND resource.labels.revision_name=`"$rev`"" `
  --limit 50 --format="value(severity,textPayload)" --freshness=1h
```

## 7. Volver atrás

Cloud Run conserva las revisiones, así que revertir es redirigir el tráfico — no hay que
reconstruir nada:

```powershell
gcloud run services update-traffic whatsapp-bot --region northamerica-south1 `
  --to-revisions whatsapp-bot-00102-26f=100
```

## 8. Dejar constancia

Actualiza la etiqueta en este README y commitea (`docs(README.md): update latest image version`),
para que la próxima persona sepa de qué número partir.

---

## Alternativa: construir en GCP (Cloud Build)

Si no tienes Docker Desktop corriendo, la imagen se puede construir en los servidores de Google.
Así se desplegó `v0.1.99`. Sustituye los pasos 1 a 3 por esto y sigue desde el paso 4.

Antes de enviar nada, revisa qué se va a subir. `gcloud` sube el directorio a un bucket de GCS,
y lo que sube lo decide `.gcloudignore`, no `.dockerignore`. El `.gcloudignore` del repo
excluye `.env`, `.env.*`, `certs/` y todo lo que ignora `.gitignore`:

```powershell
# No debe salir nada: ni .env*, ni certs/, ni .venv
gcloud meta list-files-for-upload | Select-String -Pattern '\.env|certs|\.venv'

# Construye en Cloud Build y sube la imagen al Artifact Registry (unos 2 minutos)
gcloud builds submit --tag northamerica-south1-docker.pkg.dev/hazlosano/hazlo-sano-bots/whatsapp:$env:IMAGE_TAG
```

El comando termina con `STATUS SUCCESS` y el `digest` de la imagen; guárdalo para el commit del
paso 8. La revisión de la imagen del paso 2 necesita Docker local y aquí no se hace. La
comprobación de `list-files-for-upload` la sustituye: si un archivo no se sube, no puede acabar
en la imagen.

## Ejecutar la imagen de producción en local

```powershell
$env:IMAGE_TAG="v0.1.99"; docker-compose -f docker-compose.prod.yml up
```

## Testing

The project includes a robust test suite covering all layers of the architecture.

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run BDD scenarios only
uv run pytest tests/step_defs/
```

### Coverage Areas

- **Unit Tests**: Business logic in `use_cases`, platform parsers, and prompt construction.
- **BDD Scenarios**: High-level behavioral verification of message handling.
- **Contract Tests**: Ensuring the context shared between use cases and prompt providers is consistent.

The API will be available at `http://localhost:8000` (mapped from container 8080).
The Database is exposed at `localhost:5432`.

### Connect to local DB

```bash
docker exec -it backend-db-1 psql -U postgres -d hazlosano
```

## Production Build

El procedimiento de publicación está arriba, en **[Production Build y Despliegue](#production-build-y-despliegue)**.
No construyas con `docker-compose -f docker-compose.prod.yml up -d --build` a secas: sin
`IMAGE_TAG` la imagen queda etiquetada como `latest`, que no es lo que despliega Cloud Run.

# Lis of models of google

```python
from google import genai

client = genai.Client(api_key="[ENCRYPTION_KEY]")

for m in client.models.list():
    print(m.name)
```

## TODO / Pending Enhancements

- [ ] **Security**: Implement `X-Hub-Signature-256` payload validation for the WhatsApp webhook endpoint (`/api/v1/whatsapp/webhook`) to match the Facebook Messenger security standard.
- [ ] **Security (urgente)**: Revocar el token del bot de Telegram en @BotFather (`/revoke`) y actualizar `TELEGRAM_BOT_TOKEN` en el despliegue. Quedó expuesto en los logs de producción del 2026-10-20 porque `httpx` registra la URL completa (`/bot<token>/...`).
- [ ] **Deploy**: En cada arranque, el `CMD` del `Dockerfile` (`uv run uvicorn ...`) vuelve a sincronizar e instala las dependencias de desarrollo (ruff, pygments, etc.), que `uv sync --no-dev` había dejado fuera. Eso alarga el arranque y lo hace depender de la red; el 2026-10-20 llegó a tumbar un despliegue por timeout. Arreglo probable: `uv run --no-sync` o llamar directamente a `/app/.venv/bin/uvicorn`.
- [x] **Security**: Subir el logger `httpx` a `WARNING` para que el token de Telegram no vuelva a aparecer en los logs. Hecho en `v0.1.99` (2026-12-03).

## Configuración de Telegram

Para configurar y editar el chatbot en Telegram y establecer el webhook para que el backend reciba los mensajes, sigue estos pasos:

### 1. Crear el bot en Telegram (BotFather)

1. Abre la aplicación de Telegram y busca a **@BotFather**.
2. Inicia un chat y envía el comando `/newbot`.
3. Sigue las instrucciones para darle un nombre y un nombre de usuario (debe terminar en `bot`).
4. Al finalizar, BotFather te proporcionará el **Token HTTP API**. Guárdalo, es necesario para la configuración del proyecto.

### 2. Configurar Variables de Entorno

Asegúrate de agregar el token de tu bot en el archivo de variables de entorno `.env` de tu backend:

```env
TELEGRAM_BOT_TOKEN="tu_token_generado_por_botfather"
```

### 3. Registrar el Webhook de Telegram

Telegram necesita saber a qué URL debe enviar de forma activa los mensajes entrantes de los usuarios o las interacciones a través de _Inline Queries_.

Sustituye `<TU_TOKEN>` con el token que te dio BotFather y `<TU_URL_PUBLICA>` con la dirección pública de tu servidor (ej: `https://api.tu-dominio.com` o una URL temporal de ngrok si estás en desarrollo local). La ruta final debe apuntar a tu enrutador de Telegram (generalmente `/api/v1/telegram/webhook`).

Ejecuta el siguiente comando en tu terminal (o ábrelo directamente en tu navegador web sustituyendo las variables):

```bash
curl -X POST "https://api.telegram.org/bot<TU_TOKEN>/setWebhook?url=<TU_URL_PUBLICA>/api/v1/telegram/webhook"
```

Si la respuesta tiene `"ok": true`, el webhook se habrá configurado con éxito.

### 4. Activar "Inline Queries" (Modo Integrado)

Si tu bot permite consultar y enviar artículos a través del campo de texto de Telegram usando `@tu_bot_usuario`:

1. En **@BotFather**, lanza el comando `/mybots` y elige tu bot.
2. Selecciona **Bot Settings** > **Inline Mode** y dale a **Turn on**.
3. De esta manera, el webhook también recibirá un objeto tipo `inline_query` en lugar de un `message` regular.

### 5. Edición y personalización de Comandos

Para añadir el "Menú" de comandos nativos (el botón flotante izquierdo con la barra `/`):

1. Vuelve a **@BotFather**, entra en la configuración de tu bot (`/mybots`).
2. Ve a **Edit Bot** -> **Edit Commands**.
3. Envía la lista de comandos con este formato:

   ```text
   start - Iniciar conversación
   menu - Ver nuestro catálogo
   help - Ayuda
   ```

### 6. Pruebas Locales (ej. ngrok)

Si estás probando el bot de forma local en tu computadora, Telegram requiere una URL en HTTPS. Usa `ngrok` (u otra herramienta como LocalTunnel / Cloudflare Tunnels) para exponer tu puerto:

```bash
ngrok http 8000
```

Toma la URL `https` que te genere `ngrok` y úsala en el **Paso 3** para registrar tu webhook hacia tu entorno de desarrollo (`https://1234-abcd.ngrok-free.app/api/v1/telegram/webhook`).
