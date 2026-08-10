---
name: fastapi-backend-scaffold
description: Initialize or repair this FastAPI backend's app-root clean-architecture scaffold, uv dependencies, async SQLAlchemy, Alembic, pytest, pytest-bdd, Ruff, Docker, and test environment. Use for setup, missing boilerplate, repository restructuring, dependency separation, Docker/test/migration configuration, or base folder layout. Do not use for business behavior; use fastapi-bdd-feature instead.
---

# FastAPI backend scaffold

Use this skill for setup and structural repair, not feature delivery. Preserve working repository conventions and make the minimum foundational changes needed.

## Workflow

1. Classify the task as initialization, repair, or deliberate restructuring.
2. Inspect the repository before proposing a target: package layout, imports, `pyproject.toml`, lockfiles, test configuration, Alembic, Docker, and entry points.
3. Preserve the established root package layout. This repository imports `app` from the repository root; do not introduce `src/` unless the user explicitly approves a migration plan.
4. Verify tools before use: `uv --version`, `python --version`, and `git --version` when Git work is relevant.
5. Use `uv` as the default package manager and command runner.
6. Create or repair only files that are missing, inconsistent, or demonstrably broken.
7. Validate imports, tests, lint, formatting, migrations when relevant, and application startup.
8. Report exact changes, commands, unresolved risks, and anything not validated.

For repository restructuring that changes imports or runtime behavior, also load `fastapi-bdd-feature` and pass its alignment gate before implementation.

## Established layout

Use this structure for repairs and new modules unless the repository already has a more specific local convention:

```text
app/
  api/
    endpoints/
    dependencies.py
    routes.py
  core/
  domain/
    models/
    ports/
  use_cases/
  infrastructure/
    clients/
    db/
  main.py
alembic/
  versions/
features/
tests/
  unit/
  bdd/
    step_defs/
scripts/
pyproject.toml
uv.lock
```

- `app/api/` is the FastAPI delivery boundary. The current `/api/v1` version is a route prefix; do not create `app/api/v1/` only to match a generic template.
- `app/domain/` contains business models and ports.
- `app/use_cases/` orchestrates domain behavior through ports.
- `app/infrastructure/` contains SQLAlchemy persistence and external adapters.
- `app/core/` contains shared technical configuration, not business rules.
- Add new Gherkin specifications under root `features/` and steps under `tests/bdd/step_defs/`.
- Treat `tests/features/` and `tests/step_defs/` as legacy locations to migrate deliberately, not places for new scenarios.

## Dependency management

- Add runtime packages with `uv add <package>`.
- Add development and test packages with `uv add --dev <package>`.
- Synchronize with `uv sync` and commit `uv.lock` only when the user asks for a commit.
- Run commands with `uv run <command>`.
- Do not mix unmanaged `pip install` commands into the uv workflow.
- Install only the database and external-service clients actually required.
- Prefer an existing dependency over adding an overlapping library.

In restricted environments, use:

```powershell
$env:UV_CACHE_DIR = '.uv-cache'; $env:UV_PYTHON_INSTALL_DIR = '.uv-python'; uv run <command>
```

If `uv` is unavailable, report the blocker and prefer the official installation method for the operating system. Do not silently switch package managers or mutate global tooling without the user's knowledge.

## Foundation files

- Keep project metadata, dependencies, pytest settings, and Ruff settings in `pyproject.toml`.
- Do not create `pytest.ini` while `[tool.pytest.ini_options]` exists in `pyproject.toml`.
- Do not create `requirements.txt` or `requirements-dev.txt` unless the repository explicitly adopts them for an external deployment requirement.
- Keep `.gitignore` free of secrets, local environments, caches, local databases, and generated reports.
- Keep `.dockerignore` focused on reducing build context and excluding VCS data, caches, local environments, and secrets.
- Keep the runtime entry point as `app.main:app` unless a deliberate restructuring changes it everywhere.
- Regenerate `uv.lock` whenever dependencies change.

## Architecture scaffold rules

- New domain modules must be framework-independent. Prefer dataclasses, enums, value objects, protocols/ABCs, and standard Python types.
- Put transport-only Pydantic schemas and HTTP validation under `app/api/`.
- Put ports under the established `app/domain/ports/` package.
- Put SQLAlchemy models, repositories, sessions, and persistence mapping under `app/infrastructure/db/`.
- Dependency wiring belongs at the API/application boundary.
- Some existing modules contain legacy boundary violations. A scaffold repair must not rewrite them opportunistically; do not create new violations and propose a bounded migration when relevant.
- Use explicit `app...` imports. The configured import root is `.`, not `src`.

## Async and database setup

- Use async SQLAlchemy sessions and `asyncpg` for PostgreSQL runtime access.
- Keep request-path, adapter, and scheduled-job I/O non-blocking.
- Use `aiosqlite` only where isolated tests need SQLite; do not imply SQLite proves PostgreSQL-specific migrations or types.
- Keep Alembic metadata imports and async migration configuration consistent with `app/infrastructure/db/`.
- Verify PostGIS and pgvector availability before relying on extension-dependent models or migrations.
- Do not apply, downgrade, or stamp a shared database without explicit approval.

## Testing scaffold

- Use pytest configuration already defined in `pyproject.toml` with `pythonpath = "."` and `testpaths = ["tests"]`.
- Use `pytest-asyncio` for async tests and `pytest-bdd` for executable business scenarios.
- Prefer `httpx.AsyncClient` with dependency overrides for async FastAPI integration tests.
- Keep unit tests under `tests/unit/` and new BDD step definitions under `tests/bdd/step_defs/`.
- Keep fixtures deterministic and isolated. Do not require live provider credentials for the default suite.
- Do not add placeholder examples or empty feature files that no workflow uses.

## Docker setup

- Keep local and production concerns explicit; do not bake `.env` files or credentials into images.
- Use `app.main:app` as the ASGI import path.
- Ensure the local PostgreSQL image actually provides required extensions such as PostGIS and pgvector before claiming migrations are runnable.
- Add health checks and startup ordering only where they reflect real readiness, not merely container creation.
- Keep tests/features out of production images unless runtime or deployment validation genuinely needs them.

## Validation

Choose applicable commands based on the repair:

```powershell
uv sync
uv run pytest
uv run ruff check app tests alembic scripts
uv run ruff format --check app tests alembic scripts
uv run alembic check
uv run uvicorn app.main:app --reload
```

- Use focused validation while iterating and complete applicable gates before reporting success.
- `alembic check` and startup may require configured services; report that dependency if unavailable.
- Never use mutating `ruff format` as a validation-only command. Use `ruff format --check`; format intentionally when needed.
- Never imply a blocked or skipped command passed.

## Blockers

- Resolve routine local issues when safe and reversible.
- Ask before installing system-wide tools, changing the approved package layout, using credentials, mutating shared infrastructure, or taking destructive action.
- If network or sandbox restrictions block uv, retry with the local cache paths above before declaring failure.

## Avoid

- Do not rewrite a working repository to match a generic template.
- Do not introduce `src/`, `pytest.ini`, or requirements files contrary to established configuration.
- Do not add synchronous DB drivers or blocking runtime I/O.
- Do not mix feature-delivery ceremony into setup-only work.
- Do not create speculative folders, sample endpoints, placeholder models, or duplicate configuration.

## Deliverable

Produce the smallest coherent scaffold or repair that lets the backend install, import, test, lint, migrate when configured, and start cleanly with its established `app` package layout.
