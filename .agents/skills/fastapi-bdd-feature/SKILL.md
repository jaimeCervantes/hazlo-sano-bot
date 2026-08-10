---
name: fastapi-bdd-feature
description: Implement or change FastAPI backend behavior from an approved Gherkin scenario through tests and clean-architecture code. Use for features, bug fixes, endpoints, use cases, domain rules, query/command behavior, migrations tied to behavior, and behavior-impacting refactors. Do not use for initial setup or boilerplate-only work; use fastapi-backend-scaffold instead.
---

# FastAPI BDD feature delivery

Use this skill for behavior changes. Start with product alignment, define a small observable scenario, write tests, and implement from inner to outer layers.

## Cadence

`AGENTS.md` governs delivery cadence. Autonomous delivery is the default and has only two approval checkpoints:

1. Problem / Savings / Why plus the proposed first slice.
2. The slice roadmap and Gherkin scenarios together.

After checkpoint 2, complete the slice without asking permission for routine files, commands, tests, linting, local migration generation, or reversible fixtures. Stop only for the grave actions listed in `AGENTS.md` or when a discovery invalidates the approved scope.

## Workflow

0. Run the alignment gate before writing feature code or tests. Use this template:

   ```text
   Problem:
   Savings:
   Why:
   Proposed first slice:
   Do you approve this first slice before implementation? (yes/no)
   ```

1. Ask clarifying questions only when a real blocker prevents a safe proposal. Ask at most three concise questions.
2. Confirm the work is on a relevant topic branch. If currently on `main`, create `feat/<feature>` or `fix/<bug>`; do not switch away from an existing relevant topic branch.
3. Write or update `docs/features/<feature>.md` with the ordered slices, scope, acceptance criteria, dependencies, and likely next evolution.
4. Write or update `features/<feature>.feature` with business-readable scenarios and select one priority scenario for the current slice.
5. Present the roadmap and feature file as the second and final approval checkpoint.
6. After approval, add or update tests first and confirm the selected test fails for the intended reason.
7. Implement only the approved scenario, from inner to outer layers:
   - `app/domain/`
   - `app/use_cases/`
   - `app/infrastructure/`
   - `app/api/`
8. Refactor while green. Remove duplication and boundary leaks introduced or exposed by the slice without expanding scope unnecessarily.
9. Add dependencies only when existing packages cannot solve the need cleanly. Use `uv add` or `uv add --dev`, then keep `uv.lock` synchronized.
10. If persistence models changed, generate and inspect an Alembic migration. Applying it to a shared database remains an explicit approval boundary.
11. Run focused tests during development and all applicable validation gates before completion.
12. Append the slice result to `docs/features/<feature>-bitacora.md` as required by `AGENTS.md`.
13. Report exact commands, pass/fail/skip counts, unverified risks, shared-resource writes, and a concrete next-slice option.

When the user explicitly requests step-by-step mode, stop after each repository-changing step, list the changed artifacts and purpose, and wait for acceptance before continuing.

## Gherkin rules

Keep the `.feature` file executable, compact, and centered on observable business behavior.

```gherkin
Feature: <business capability>

  Context:
  - Problem: <real friction>
  - Savings: <time, money, risk, frustration, or operational load saved>
  - Why: <connection to the broader goal>

  As a <role>
  I want <capability>
  So that <benefit>

  @slice-1
  Scenario: <observable behavior>
    Given <concrete starting state>
    When <action or event>
    Then <observable result>
```

- Keep Problem, Savings, and Why in the feature description so the specification is understandable alone.
- Use concrete values from approved requirements, seeds, or stable fixtures. Never read production data merely to make a scenario concrete.
- Use `Scenario Outline` and `Examples` when a rule has multiple meaningful cases, boundaries, mappings, or accepted/rejected inputs.
- Use a data table when verifying structured stored state is clearer than many chained steps.
- Tag scenarios by slice (`@slice-1`, `@slice-2`). Tag later slices `@future`, keep them coarse, and do not bind or bulk-register them until current.
- Keep implementation details such as table names, ORM calls, and provider SDK methods out of business scenarios unless the behavior is explicitly technical.
- Map every current scenario to pytest-bdd tests. Keep feature and step wording synchronized.
- For a narrow unit-level regression with no useful business workflow, a `.feature` update may be skipped only when the reason is recorded in the roadmap and the regression test describes the behavior clearly.

## Testing strategy

Apply the testing pyramid and keep each test at the lowest layer that proves the behavior:

1. Unit tests for domain and use-case rules using fakes for ports.
2. Pytest-bdd tests for the approved cross-layer business scenario.
3. Async API/integration tests with `httpx.AsyncClient` and dependency overrides when routing, validation, transactions, or adapter wiring matters.
4. Real external-service tests only when explicitly required; otherwise stub at the HTTP/client boundary.

- Keep tests small, isolated, deterministic, and free of shared mutable state.
- Reuse existing fixtures, factories, fakes, and builders before adding another abstraction.
- Avoid mocking the unit under test. Mock or fake outer boundaries.
- Assert outcomes and contracts, not private implementation details.
- A red test must fail for the intended missing behavior, not because of a broken fixture or environment.
- Do not implement later scenarios before the current slice is green.

## Implementation rules

- Use imports rooted at `app`; this repository does not use a `src/` package layout.
- New domain code must remain independent of FastAPI, SQLAlchemy, settings, concrete clients, and transport-only Pydantic schemas.
- Use cases depend on domain models and ports, not `app.infrastructure` implementations or FastAPI APIs.
- Infrastructure implements ports and owns SQLAlchemy models, repositories, and external clients.
- `app/api/` owns routing, dependency wiring, HTTP validation, and domain/application error mapping.
- Make database and HTTP I/O async. Do not block the event loop with sync clients or heavy CPU work.
- Catch specific errors at the API boundary and return structured responses without leaking secrets or provider internals.
- Keep business-critical decisions deterministic. Do not delegate prices, payments, order state transitions, or authorization to an LLM.
- Prefer the smallest correct change and existing abstractions over speculative frameworks or compatibility layers.
- Split files when they mix orchestration, persistence, mapping, and transport concerns.

## Migration rules

When SQLAlchemy models under `app/infrastructure/db/` change:

1. Generate a migration with `uv run alembic revision --autogenerate -m "<description>"`.
2. Inspect generated operations, names, indexes, constraints, data backfills, and `downgrade()` manually.
3. Add migration-focused tests or checks when data transformation or compatibility is non-trivial.
4. Run `uv run alembic check` when a configured database is available.
5. Never apply, downgrade, or stamp a shared database without explicit approval.

## Validation

Run focused tests first, then all applicable gates:

```powershell
uv run pytest <focused-test-path>
uv run pytest
uv run ruff check app tests alembic scripts
uv run ruff format --check app tests alembic scripts
```

Use the local uv cache prefix from `AGENTS.md` if sandbox permissions require it. Report commands that were actually run and clearly identify anything skipped or blocked.

## Blockers

- In autonomous mode, resolve routine blockers with best judgment and continue. Record deviations in the bitacora.
- Ask only when an action is irreversible/externally consequential, scope is invalidated, credentials or inaccessible infrastructure are required, or two materially different product behaviors cannot be inferred safely.
- Never silently skip a required validation or claim success from a test that did not run.

## Avoid

- Do not turn the alignment gate into repeated ceremony after the two approvals.
- Do not stop after Gherkin when the approved slice can be implemented now.
- Do not create new work under `src/` or add new BDD scenarios to legacy `tests/features/`.
- Do not let API or infrastructure dependencies leak inward.
- Do not overbuild multiple slices before learning from the first green scenario.
- Do not apply migrations or write fixtures to shared resources without respecting the boundaries in `AGENTS.md`.
