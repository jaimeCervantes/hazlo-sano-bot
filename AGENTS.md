# Backend instructions

This repository is a Python 3.12 FastAPI backend. Keep this file focused on persistent repository norms and use the dedicated skills for detailed scaffolding and feature-delivery workflows.

## Skill invocation (mandatory)

Before any repository-changing task, load the relevant skill with the `Skill` tool:

- `fastapi-backend-scaffold`: project initialization, missing or broken boilerplate, repository restructuring, dependencies, Docker, migrations/test setup, or base folder layout.
- `fastapi-bdd-feature`: feature, bugfix, endpoint, use-case, domain behavior, query/command behavior, or refactor with behavior impact.

Do not implement until the relevant skill is loaded. For documentation-only or agent-configuration work, no backend skill is required.

## Feature alignment gate (mandatory)

Before implementing a feature or behavior change, ask and capture:

- `Problem`: the real friction being solved.
- `Savings`: expected savings in time, money, frustration, risk, or operational load.
- `Why`: connection to the broader product goal.

Propose the smallest valuable first slice and obtain explicit approval before writing feature code or tests.

## Autonomous delivery mode (default)

After alignment, deliver the approved slice end-to-end without stopping for routine per-file or per-command approvals.

- Before coding, create or update `docs/features/<feature>.md` with the slice roadmap, scope, and acceptance criteria, and `features/<feature>.feature` with the planned scenarios.
- The only approval checkpoints are:
  1. Problem / Savings / Why plus the proposed first slice.
  2. The slice roadmap and Gherkin scenarios together.
- Once checkpoint 2 is approved, write tests first, implement from inner to outer layers, refactor as needed, and run validation to completion.
- Future scenarios may be coarse and tagged `@future`; do not bind or implement them until their slice is current.
- After each completed slice, append to `docs/features/<feature>-bitacora.md`. Record objective, decisions and rationale, touched areas, commands, validation results with counts, roadmap deviations, and follow-ups. End with `Recap` and `Proximos pasos (opciones)`.
- Interrupt only for an irreversible or externally consequential action: destructive changes to data that is not yours, applying or rolling back a migration on a shared database, force-pushing, exposing/rotating secrets, publishing/deploying externally, or a discovery that invalidates the approved scope.
- Tests, linting, local migration generation, and reversible fixtures are routine. Run them without asking and report the results accurately.
- If the user requests step-by-step mode, use the per-artifact checkpoints in the feature skill for that task.

## Branching and Git

- If feature work starts on `main`, create `feat/<feature>` or `fix/<bug>` before the first artifact-changing step. If already on a relevant topic branch, remain there.
- Use one branch for the roadmap; slices may be separate commits when the user asks for commits.
- Never commit, push, merge, or open a PR unless the user explicitly requests it.
- Preserve unrelated worktree changes and never rewrite or discard work you did not create.

## Tooling baseline

- Use `uv` for dependency management and command execution.
- Add runtime dependencies with `uv add <package>` and development/test dependencies with `uv add --dev <package>`.
- Run project commands with `uv run <command>` unless a repository-native wrapper already exists.
- Keep dependency and pytest configuration in `pyproject.toml`; do not add `requirements*.txt` or `pytest.ini` unless the repository deliberately changes standards.
- In a restricted environment, prefix uv commands with `$env:UV_CACHE_DIR = '.uv-cache'; $env:UV_PYTHON_INSTALL_DIR = '.uv-python';`.

## Repository structure

The repository uses the root as its import root. Do not introduce a `src/` package layout.

- `app/api/`: FastAPI endpoints, dependencies, routing, transport validation, and exception mapping. API versioning is currently provided by the `/api/v1` route prefix, not an `app/api/v1/` directory.
- `app/domain/models/`: business entities and value objects.
- `app/domain/ports/`: repository and service interfaces.
- `app/use_cases/`: application orchestration.
- `app/infrastructure/`: SQLAlchemy persistence and external service adapters.
- `app/core/`: shared configuration and technical setup.
- `features/`: current Gherkin specifications.
- `tests/bdd/step_defs/`: preferred pytest-bdd step definitions.
- `tests/step_defs/` and `tests/features/`: legacy BDD locations; do not add new scenarios there, but keep them passing until migrated.
- `alembic/versions/`: database migrations.

Use imports rooted at `app`, for example `from app.domain...`; never import through `src`.

## Architecture rules

- Dependencies point inward: API and infrastructure may depend on use cases/domain, never the reverse.
- New domain code must not depend on FastAPI, SQLAlchemy, transport-specific Pydantic schemas, settings, or concrete clients.
- Use cases depend on domain models and ports, not concrete infrastructure or FastAPI.
- Keep transport schemas and HTTP concerns in `app/api/` and SQLAlchemy models/repositories in `app/infrastructure/db/`.
- Some legacy modules do not yet satisfy these boundaries. Do not expand those violations; when touching them, improve the boundary within the approved slice and protect the change with tests.
- Prefer focused modules with one dominant responsibility. Split orchestration, mapping, persistence, and external-client concerns before a file becomes a mixed implementation unit.

## Runtime rules

- Database and HTTP I/O in request, use-case, adapter, and scheduled-job paths must be async and non-blocking.
- Use the existing async SQLAlchemy/PostgreSQL stack; use `aiosqlite` only for isolated tests that need it.
- Keep heavy CPU work off the event loop.
- Catch specific exceptions at `app/api/` and map them to structured HTTP errors. Do not leak secrets or raw provider/database errors.
- Business-critical values such as prices, order state, and payment decisions must remain deterministic; an LLM may explain or classify but must not own those decisions.

## Coding and testing rules

- Add strict type hints to every public function and method.
- Use `snake_case` for functions and variables and `PascalCase` for classes.
- Add docstrings only where business logic is non-obvious.
- Follow existing conventions before introducing new abstractions or dependencies.
- Add or update tests for every behavior change; write the relevant failing test before implementation.
- Keep tests isolated and avoid shared mutable state.
- Prefer unit tests for domain/use-case logic, pytest-bdd for business behavior, and async integration tests with `httpx.AsyncClient` only where real wiring matters.
- Search for existing ports, fixtures, builders, and adapters before creating near-duplicates.

## Database migrations

- If SQLAlchemy models change, create an Alembic migration and inspect both `upgrade()` and `downgrade()`.
- Generate migrations locally with `uv run alembic revision --autogenerate -m "<description>"`. For a
  migration that only alters a Postgres enum (`ALTER TYPE ... ADD VALUE`), write it by hand following
  the pattern of a prior enum migration (e.g. `af4dcd1f9a17_add_values_to_orderstatus_enum.py`) —
  autogenerate does not detect enum-value changes.
- Apply pending migrations with `uv run alembic upgrade head`. **This targets whatever `DATABASE_URL`
  is set in `.env`** — today that is the shared Supabase instance
  (`aws-1-us-east-1.pooler.supabase.com`), not a local database. There is no separate "apply to prod"
  command: running this here **is** the shared-database action, so it needs the explicit approval
  called out above before it runs, not just before deciding to write the migration.
- **Prerequisite, not checked into git:** `alembic/env.py` pins the connection to
  `certs/prod-ca-2021.crt` whenever `DATABASE_SSL_REQUIRED=true` (the default). `certs/` is
  gitignored, so a fresh checkout is missing the file and `alembic upgrade`/`current` fail with
  `FileNotFoundError` before ever reaching the database. Download the CA certificate from the
  Supabase dashboard (Project Settings → Database → SSL Configuration → "Download certificate")
  and save it at `certs/prod-ca-2021.crt` in the repo root. Do not work around this by setting
  `DATABASE_SSL_REQUIRED=false` — that drops the certificate pin instead of fixing the missing file.
- Check what is already applied with `uv run alembic current` (reads the shared DB's version row) and
  `uv run alembic history` (reads only local files, no DB connection).
- Do not apply, downgrade, or stamp a shared database without explicit approval.
- Verify the target database supports required PostgreSQL extensions such as PostGIS and pgvector before applying extension-dependent migrations.

## Default validation

Run the smallest focused command during development, then the complete applicable gates before reporting completion:

- `uv run pytest`
- `uv run ruff check app tests alembic scripts`
- `uv run ruff format --check app tests alembic scripts`
- `uv run alembic check` when models or migrations change and a configured database is available.
- `uv run uvicorn app.main:app --reload` for an explicit local smoke test.

If a command cannot run, state exactly what was skipped, why, and what remains unverified. Never imply a validation passed when it was not executed.

## Change checklist

1. Approved behavior and acceptance criteria are satisfied.
2. Architecture boundaries are preserved or improved.
3. Configuration and migrations are validated explicitly when touched.
4. Tests cover the changed behavior and applicable quality gates pass.
5. Backward compatibility and operational risk are assessed.
