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
│ /api/whatsapp/incoming                   │
│ (FastApi API Route)                      │
│                                          │
│ - Valida firma WhatsApp                  │
│ - Extrae phone, text, messageId          │
│ - Guarda rawMessage (logs)               │
└─────────────┬────────────────────────────┘
              │
              ▼
┌──────────────────────────────────────────┐
│ CONVERSATION STATE MANAGER               │
│ (Firestore / Redis / PostgreSQL)         │
│                                          │
│ - Estado actual del usuario              │
│ - Pedido en progreso                     │
│ - Última intención                       │
│ - Nivel automatización                   │
└─────────────┬────────────────────────────┘
              │
              ▼
┌──────────────────────────────────────────┐
│ INTENT ROUTER (Reglas duras)              │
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
│ LÓGICA FIJA   │   │   MODELO / LLM            │
│ (sin IA)      │   │ /api/ai/respond           │
│               │   │                           │
│ - Menú        │   │ - Texto persuasivo        │
│ - Precios     │   │ - Salud / hábitos         │
│ - Stock       │   │ - CTA emocional           │
│ - Cantidades  │   │ - Sugerencias             │
└───────┬───────┘   └─────────────┬────────────┘
        │                          │
        └──────────┬───────────────┘
                   ▼
┌──────────────────────────────────────────┐
│ RESPONSE BUILDER                          │
│                                          │
│ Convierte respuesta a:                   │
│ - Texto WhatsApp                         │
│ - Botones                                │
│ - Listas                                 │
│ - Confirmaciones                         │
└─────────────┬────────────────────────────┘
              │
              ▼
┌──────────────────────────┐
│ /api/whatsapp/send       │
│                          │
│ - Envía mensaje final    │
│ - Maneja errores         │
└─────────────┬────────────┘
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

→ Intent Router: pedido_comida
→ Estado: ordering
→ Backend pregunta cantidad
→ Usuario responde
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
Sistema ejecuta acción
↓
Siguiente estado

# Communication model between layers

```json
{
  "intent": "pedido_comida | ver_menu | salud | estado_pedido | humano",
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
      "id": "102290129340398",
      "changes": [
        {
          "value": {
            "messaging_product": "whatsapp",
            "metadata": {
              "display_phone_number": "15550783881",
              "phone_number_id": "106540352242922"
            },
            "contacts": [
              {
                "profile": {
                  "name": "Sheena Nelson"
                },
                "wa_id": "16505551234"
              }
            ],
            "messages": [
              {
                "from": "16505551234",
                "id": "wamid.HBgLMTY1MDM4Nzk0MzkVAgASGBQzQTRBNjU5OUFFRTAzODEwMTQ0RgA=",
                "timestamp": "1749416383",
                "type": "text"
                "text": {
                  "body": "Does it come in another color?"
                }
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
modelos (database.py)                   base de datos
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

# Run migrations, you can open a new terminal and run:
docker-compose exec backend alembic upgrade head
```

The API will be available at `http://localhost:8000` (mapped from container 8080).
The Database is exposed at `localhost:5432`.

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
