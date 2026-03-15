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

## Testing

The project includes a robust test suite covering all layers of the architecture.

```bash
# Run all tests
venv\Scripts\python -m pytest

# Run with verbose output
venv\Scripts\python -m pytest -v

# Run BDD scenarios only
venv\Scripts\python -m pytest tests/step_defs/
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

```bash
# Build and run for production (detached mode)
docker-compose -f docker-compose.prod.yml up -d --build
```

# Lis of models for genai

gemini-2.5-flash  
gemini-2.5-pro
gemini-2.0-flash  
gemini-2.0-flash-001
gemini-2.0-flash-exp-image-generation  
gemini-2.0-flash-lite-001  
gemini-2.0-flash-lite  
gemini-exp-1206  
gemini-2.5-flash-preview-tts
gemini-2.5-pro-preview-tts  
gemma-3-1b-it
gemma-3-4b-it
gemma-3-12b-it
gemma-3-27b-it
gemma-3n-e4b-it
gemma-3n-e2b-it  
gemini-flash-latest
gemini-flash-lite-latest
gemini-pro-latest  
gemini-2.5-flash-lite
gemini-2.5-flash-image  
gemini-2.5-flash-preview-09-2025
gemini-2.5-flash-lite-preview-09-2025
gemini-3-pro-preview  
gemini-3-flash-preview
gemini-3-pro-image-preview
nano-banana-pro-preview  
gemini-robotics-er-1.5-preview
gemini-2.5-computer-use-preview-10-2025  
deep-research-pro-preview-12-2025
gemini-embedding-001  
aqa
imagen-4.0-generate-preview-06-06
imagen-4.0-ultra-generate-preview-06-06  
imagen-4.0-generate-001  
imagen-4.0-ultra-generate-001
imagen-4.0-fast-generate-001  
veo-2.0-generate-001
veo-3.0-generate-001  
veo-3.0-fast-generate-001
veo-3.1-generate-preview  
veo-3.1-fast-generate-preview
gemini-2.5-flash-native-audio-latest
gemini-2.5-flash-native-audio-preview-09-2025  
gemini-2.5-flash-native-audio-preview-12-2025

## TODO / Pending Enhancements

- [ ] **Security**: Implement `X-Hub-Signature-256` payload validation for the WhatsApp webhook endpoint (`/api/v1/whatsapp/webhook`) to match the Facebook Messenger security standard.
