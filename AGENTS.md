# 🤖 Agile AI Protocol: The 3 Principles & Technical Excellence

**Goal:** Deliver software in small batches with clear behavior, strong feedback loops, and a maintainable architecture that accepts requirements will evolve.

## 🎯 The Core Thesis: Valuable Software

Real software value is not just "it works now," but its continuous adaptability to changing user needs. It must be flexible, understandable, and sustainable to maintain a steady delivery speed without friction.

When software becomes hard to modify, it loses value and client trust.

---

## 🏛️ Principle 1: Personas y Justicia (People-Centric Architecture)

_“Communication, motivation, and shared justice determine the product quality”_. We respect our "future self," our teammates, and our clients by ensuring clarity and sustainability.

### Technical Operationalization:

- **Clean Architecture (Mandatory):** AI `MUST` separate business logic from technical implementation.
- `domain/`: Pure business rules. No frameworks or DB imports.
- `use_cases/`: Orchestrates domain and interfaces (ports).
- `infra/` or `infrastructure/`: Concrete adapters (DB, API clients, external services).
- `app/`: Delivery layer (FastAPI, Pydantic schemas, DI).
- `core/` or `shared/`: Core shared utilities and configurations.
- **Import Boundaries:** `domain` and `use_cases` `MUST NOT` import from `infra` or `app`. Frameworks are tools, not core dependencies.
- **Readability as Justice:** AI `MUST` prefer clarity over cleverness. Use explicit names and avoid deep nesting to reduce cognitive load.
- **BDD (Gherkin):** AI `MUST` validate behavior with concrete examples before coding to ensure the client receives what they actually need.

---

## 🏛️ Principle 2: Simplicidad y Lotes Pequeños (The "Small Batch" Flow)

_“Complex problems are mastered by dividing them”_. We use small units to reduce mental load and accelerate learning.

### Technical Operationalization:

- **Async-First Policy:** To maintain system simplicity and high performance, all I/O (DB, HTTP, File) `MUST` be asynchronous. Endpoints `MUST` use `async def`.
- **Database Async Policy:** Use async drivers and transactions in `infra/db`. Synchronous DB calls are strictly prohibited.
- **Small Batch Delivery:**
- Tasks `MUST` be shippable in increments of day of effort.
- Pull Requests (PRs) `SHOULD` be kept small (target lines) to ensure precise reviews.
- **Experimentation:** Use **Feature Flags** or **Spikes** for uncertain features to innovate fast and cheap.

---

## 🏛️ Principle 3: Retroalimentación y Adaptación (Continuous Learning)

_“Feedback nurtures growth and keeps the team focused on the purpose”_. We learn from every version instead of trying to be perfect in the first one.

### Technical Operationalization:

- **CI Gates (The Safety Net):** Automated pipelines (Linting, Type checks, Testing) are mandatory to provide immediate feedback.
- **Testing Strategy:**
- **TDD/BDD:** Write failing scenarios first to validate behavior before implementation.
- **Isolation:** Tests `MUST NOT` share mutable state.
- **FastAPI Testing:** Use `httpx.AsyncClient` for integration tests touching async flows.
- **Definition of Done (DoD):** A task is only "Done" if:

1. Architecture boundaries are respected.
2. CI is green.
3. Tests are added/updated.
4. Technical debt is explicitly tracked (`TODO` + Ticket).

- **Checkpoints:** Use frequent demos and reviews to avoid "value debt" and ensure alignment with user needs.

---

# 🛠️ Entry Criteria: Before You Code

Implementation can start only if all are present:

1. Outcome statement (1-3 sentences):
   - What problem is solved?
   - Who benefits?
   - Why this matters now?
2. At least one concrete behavior example:
   - Preferred: Gherkin scenario
   - Alternative: Given/When/Then or input/output example
3. Explicit acceptance criteria
4. Expected evolution note:
   - What is likely to change next?
   - How does this increment keep that change easy?

If any item is missing:

- `MUST` request clarification before implementation.

---

# Delivery Workflow (Agent/Human)

1. Clarify scope and constraints
2. Define smallest shippable increment (<= 1 day effort)
3. Add failing tests/spec examples first
4. Implement minimal code to satisfy behavior
5. Refactor while preserving behavior
6. Run quality gates locally
7. Open small PR with validation evidence

If work is too big to test or review:

- `MUST` split into smaller tasks/PRs.

---

# Architecture Rules (Clean Architecture)

Reference:

- https://8thlight.com/blog/uncle-bob/2012/08/13/the-clean-architecture.html
- https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html

## Layer responsibilities

- `domain/`: pure business rules. No framework, no DB, no scheduler imports.
- `use_cases/`: orchestrates domain and interfaces (ports).
- `infra/`: concrete adapters (DB, clients, scheduler, external services).
- `app/`: FastAPI delivery layer only (HTTP, validation, DI, routing). Endpoints are async-first.

## Import boundaries

- `domain` MUST NOT import `infra` or `app`.
- `use_cases` MAY import `domain` and `ports`, MUST NOT import concrete infra.
- `infra` implements interfaces defined by `domain`/`use_cases`.
- `app` wires dependencies and exposes HTTP APIs.

## Database Async Policy (Mandatory)

- All database connections and database operations `MUST` be asynchronous.
- `MUST` use async DB drivers/clients and async sessions/transactions in `infra/db`.
- `MUST NOT` introduce synchronous DB calls inside request handlers, use cases, jobs, or adapters.
- If a legacy sync component exists, migration to async `MUST` be planned and tracked before expanding that area.

## Async-First Execution Policy (Mandatory)

- Endpoints `MUST` be declared as `async def` by default.
- Any code path that performs I/O `MUST` be asynchronous (DB, HTTP, queues, file/network I/O, cache, broker).
- `use_cases` and `infra` interfaces/adapters `MUST` be async when they orchestrate or execute I/O.
- Scheduled jobs `MUST` use async execution when they perform I/O.
- Synchronous code is allowed only for pure CPU-bound/business logic with no I/O.
- CPU-bound heavy work `MUST NOT` block the event loop (move to worker/thread/process strategy when needed).

Frameworks are tools, not core business dependencies.

# Repository Structure (Target)

```text
src/
  app/
    api/v1/routers/
    api/v1/schemas/          # Pydantic models for HTTP only
    deps/
    main.py
  domain/
    models/
    services/
    errors.py
    ports.py
  use_cases/
    commands/
    queries/
  infra/
    db/
    clients/
    scheduler/
    services/
  shared/
features/                    # .feature files
tests/
  unit/
  integration/
  contract/
  bdd/step_defs/             # or tests/steps (pick one and stay consistent)
alembic/
requirements.txt
```

---

# Code Quality Standards

## Readability

- `MUST` prefer clarity over cleverness.
- `MUST` use explicit names.
- `MUST` keep functions focused and small.
- `MUST` avoid hidden side effects and deep nesting.

## Style references

- Python: https://github.com/zedr/clean-code-python
- JS (if shared/frontend): https://github.com/ryanmcdermott/clean-code-javascript

---

# BDD and Testing Policy

## BDD rules

- `MUST` keep scenarios business-readable.
- `MUST` map each scenario to automated tests.
- `SHOULD` keep implementation detail out of feature files.
- `SHOULD` activate virtual environment before running tests

Paths:

- `features/*.feature`
- Step defs: `tests/bdd/step_defs/*.py` (or `tests/steps/` consistently)

## pytest rules

- `MUST` add or update tests for behavior changes.
- `SHOULD` write failing tests/spec first.
- `MUST` keep tests isolated (avoid shared mutable state).
- `SHOULD` activate virtual environment before running tests

Test layers:

- Unit: domain + use_cases
- Integration: API + infra adapters
- Contract: only where explicit API contracts exist

FastAPI tests:

- Prefer `httpx.AsyncClient` for API/integration tests touching async flows.
- Use `TestClient` only for strictly synchronous tests that do not touch DB operations.
- Use dependency overrides for isolation.
- Async endpoint tests `SHOULD` run with async test support (`pytest-asyncio` or `anyio`).

---

# APScheduler Reliability Rules

Scheduled jobs:

- `MUST` be idempotent where possible.
- `MUST` be observable (logs/metrics).
- `MUST` be safe to retry.
- `MUST` call use cases (no business logic embedded in scheduler).
- `MUST` have at least one clear test strategy.

---

# Branch, PR, and Azure Repos Policies

Branch naming:

- `feature/<ticket>-<slug>`
- `bugfix/<ticket>-<slug>`
- `hotfix/<ticket>-<slug>`

Protected branch expectations:

- PR required
- Build validation required
- Reviewer minimum: 1 (2 for critical services if configured)
- Resolve comments if policy enabled
- Squash merge preferred unless repo standard differs

PR requirements:

- Link ticket/story
- Explain `what`, `why`, and `how validated`
- Explain how the change preserves or improves evolvability/maintainability
- Include tests for behavior changes
- Keep PR small (target <= ~250 changed lines)

Hotfix:

- Highest review priority
- Minimal and risk-aware diff

---

# 11) CI Gates (Merge Blockers)

On every PR:

- Formatting (black/ruff format if used)
- Linting (ruff recommended)
- Type checks (mypy where feasible)
- Unit tests
- Integration tests (as applicable)
- Security baseline (pip-audit or equivalent if enabled)

Merge is blocked until CI is green.

---

# Definition of Ready / Done Checklists

## DoR (must be true to start)

- Outcome statement exists
- Concrete example exists
- Acceptance criteria explicit
- Expected evolution note is documented
- Work split to <= 1 day or split plan exists
- Dependencies/risks listed

## DoD (must be true to close)

- Architecture boundaries respected
- Tests added/updated
- BDD scenario updated for behavior changes
- CI green
- PR reviewed and feedback addressed
- No unnecessary coupling introduced (or justification documented)
- Debt explicitly tracked

---

# Quick Templates

## Outcome statement template

`For <user>, enable <capability> so that <measurable value>.`

## Gherkin template

```gherkin
Scenario: <business behavior>
  Given <context>
  When <action>
  Then <expected outcome>
```

## PR validation template

- `What`: ...
- `Why`: ...
- `Validation`: tests run, scenarios covered, notable logs/screenshots
