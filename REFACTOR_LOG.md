# Refactor Log: Clean Architecture Transition

This document logs the transition of the HazelSano Food Bot from a monolithic structure to a modular Clean Architecture.

## Motivation

The original structure was becoming difficult to scale as more models and entities were added. To improve maintainability and testability, we moved to a Clean Architecture approach where the Domain logic is decoupled from external frameworks and the Infrastructure layer.

## Timeline & Changes

### Phase 1: Domain Layer Restoration

- [x] Defined pure Domain Entities in `app/domain/models/`.
- [x] Defined Interfaces (Ports) in `app/domain/ports/` to decouple business logic from repositories and services.

### Phase 2: Infrastructure Modularization

- [x] **Database Models**: Split the monolithic `models.py` into individual entities in `app/infrastructure/db/models/`.
- [x] **Repositories**: Split `repositories.py` into modular repositories in `app/infrastructure/db/repositories/`.
- [x] **External Clients**: Moved WhatsApp and AI logic to dedicated clients in `app/infrastructure/clients/`.
- [x] **Alembic**: Updated `env.py` and model aggregators to support the new modular structure.

### Phase 3: Use Case Extraction

- [x] Extracted orchestration logic from endpoints into `app/use_cases/`.
- [x] Refactored `handle_order_intent` into a dedicated `OrderUseCases` for better responsibility management.

### Phase 4: Application Layer & Dependency Injection

- [x] Consolidated all dependencies into `app/api/dependencies.py`.
- [x] Standardized FastAPI `Depends()` usage in endpoints.
- [x] Updated the WhatsApp webhook to handle background processing through injected use cases.

### Phase 5: Verification & Cleanup

- [x] **Testing**: Updated the entire test suite (Unit, BDD, Integration) to work with the new structure.
- [x] **Logging**: Implemented an `AiTrainingLog` feature to store data for future model fine-tuning.
- [x] **Cleanup**: Removed all legacy monolithic files (`models.py`, `repositories.py`, `entities.py`, etc.).

### Phase 6: Channel-Agnostic Refactoring

- [x] **Generalization**: Renamed `WhatsAppService` to a generic `MessagingService` port.
- [x] **Model Decoupling**: Introduced `IncomingMessage` domain model to isolate the business logic from platform-specific payload formats.
- [x] **Database Neutrality**: Renamed `phone_number` to `external_id` and `whatsapp_id` to `external_message_id` in the database schema to support non-phone based platforms (Instagram, Messenger).
- [x] **Payload Isolation**: Extracted WhatsApp-specific JSON parsing into a dedicated `WhatsAppPayloadParser` in the infrastructure layer.

### Phase 7: Robust Testing and Contract Validation

- [x] **Contract Testing**: Added `test_prompt_provider.py` to validate the contract (context dictionary) between use cases and AI prompt strategies.
- [x] **Parser Testing**: Implemented unit tests for `WhatsAppPayloadParser` to ensure reliable webhook processing.
- [x] **Client Testing**: Added comprehensive tests for `WhatsAppClient`'s country-specific phone formatting logic.
- [x] **Order Logic Verification**: Created `test_order_use_cases.py` to cover all edge cases of the ordering system (fuzzy matching, quantity updates, etc.).

### Phase 8: Semantic Search & Rich Media Integration

- [x] **Vector Database**: Integrated `pgvector` to the PostgreSQL database to store and query product embeddings using cosine similarity.
- [x] **Rich Multimedia Messaging**: Expanded the `MessagingService` port with a `send_product_message` method and implemented it for WhatsApp to send interactive catalogs (Image + Name + Description + Price + URL).
- [x] **Embedding Automation**: Created `ProductUseCases` to handle creation and updates of products while automatically generating textual embeddings using the `GeminiEmbeddingService`.
- [x] **Intelligent Follow-ups**: Updated `MessageUseCases` to parse the AI model's output (confidence + response) and automatically dispatch rich multimedia product cards if the intent suggests a product or if the semantic similarity is above a threshold.
- [x] **Intent Standardization**: Refactored the internal application state to use strict English labels for all intents (e.g., `Order food`, `See menu`, `Sleep and rest`) per the client specifications.

## Comparison: Old vs New Structure

| Feature                  | Legacy Structure                          | Clean Architecture                      |
| ------------------------ | ----------------------------------------- | --------------------------------------- |
| **Logic Placement**      | Mixed in `endpoints` and `services.py`    | Centralized in `use_cases`              |
| **Data Models**          | Single `models.py` (SQLAlchemy dependent) | Pure Python Entities in `domain/models` |
| **Persistence**          | Tightly coupled repositories              | Repository interfaces in `domain/ports` |
| **Dependency Injection** | Manual instantiation or scattered DI      | Centralized in `api/dependencies.py`    |
| **Testing**              | Hard to mock external services            | Easy to mock via Domain Ports           |

## Future Extensibility

With the current architecture, adding a new provider (e.g., Telegram or OpenAI) only requires implementing a new Client in `infrastructure/` that adheres to the established Domain Ports, without touching the core business logic.
