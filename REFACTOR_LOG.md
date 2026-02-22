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

### Phase 6: Prompt Strategy Extraction

- [x] **Decoupling**: Extracted hardcoded prompt logic from `GeminiIntentResolver` into a dedicated `PromptProvider` interface.
- [x] **Multi-Platform Support**: Implemented `HazloSanoPromptProvider` to allow for distinct prompts across WhatsApp, Messenger, and Instagram DMs without changing the core resolver.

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
