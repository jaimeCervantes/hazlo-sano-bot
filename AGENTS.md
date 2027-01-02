# HazloSano bot

FastAPI backend of the HazloSano chatbot. It answers people on WhatsApp, Messenger and Telegram, and its scripts
publish posts to social networks.

- **Runtime shape**: HTTP API that receives webhooks, plus command-line scripts in `scripts/`.
- **Data ownership**: PostgreSQL database shared with the HazloSano website (`comida-justa`, a sibling repository).
  The two share the database; the website does not call this API.

This file holds only what is true of this repository. How to work lives in the skills.

## Skills

Load the matching skill before any task that changes the repository. Documentation and agent configuration need none.

- Setup, structure, dependencies, Docker: `fastapi-backend-scaffold`
- Features, fixes, refactors and any behavior change: `fastapi-bdd-feature`
- Reviews: `review-pr`; on demand, `review-silent-failures` and `review-behavior-coverage`

They are generated from `hs-agent-skills` and git ignores them, so never edit them here. If they are missing, or to
change the version, run this from the repository root and start a new session:

```
uvx --from "git+https://github.com/jaimeCervantes/hs-agent-skills@0.2.0" hs-agent-skills sync --skill fastapi-backend-scaffold --skill fastapi-bdd-feature --skill review-pr --skill review-silent-failures --skill review-behavior-coverage
```

Use `uvx`, not `uv add`: the Docker image has no `git`, which a dependency from a git repository needs.

## Commands

- **Validation gates**:
  - `uv run pytest --ignore=tests/test_search_golden.py`
  - `uv run ruff check app tests alembic scripts`
  - `uv run ruff format --check app tests alembic scripts`
- **Test setup**: specs in `features/`, steps in `tests/bdd/step_defs/`, unit tests in `tests/unit/`. HTTP is faked with
  `httpx.MockTransport` or mocks; tests that store data use in-memory SQLite. `tests/features/` and `tests/step_defs/`
  are legacy: keep them passing and add nothing there.
- **`@future` scenarios**: bind scenarios one by one with `@scenario`, and leave the `@future` ones unbound. Nothing in
  `pyproject.toml` deselects them, so `scenarios(...)` on a file that has one breaks the suite.
- **Configuration** of pytest and ruff goes in `pyproject.toml`. Do not add `pytest.ini` or `requirements*.txt`.
- **Python**: `.python-version` pins 3.13, the version of the Docker image. The code still supports 3.12.
- **Never without asking**, because they use the shared database or real accounts:
  - `tests/test_search_golden.py` and every script in `scripts/` that opens the database, even to read;
  - `alembic current`, `upgrade`, `downgrade`, `stamp` and `check`. `alembic heads` and `history` only read local files;
  - `scripts/publish.py`, which publishes to the real social accounts.

## Structure

- **Package root**: `app/`, at the root of the repository. There is no `src/`: where a skill says `src/<package>/`, read
  `app/`, and import from `app...`.
- **Layer folders**:
  - `app/domain/models/` and `app/domain/ports/`: entities, value objects and interfaces.
  - `app/use_cases/`: orchestration.
  - `app/infrastructure/`, the skills' `infra/`: `db/` (SQLAlchemy models and repositories), `clients/` (external
    services, payload parsers, prompts, social networks) and `content/`.
  - `app/api/`, the skills' `app/`: `endpoints/`, `routes.py` and `dependencies.py`, where the adapters are wired.
  - `app/core/`: settings.
- **Architecture rules**: domain models are Pydantic `BaseModel`s, and that is accepted here. The domain still takes
  nothing from FastAPI, SQLAlchemy, settings or a concrete client. Three use cases already break the boundary:
  `messages/search.py` and `messages/session.py` import a SQLAlchemy model, and `messages/orchestrator.py` reads
  settings. Do not add more; when a slice touches one, improve it within the slice.
- **Context files**: before changing an area, read its notes in `docs/features/`. Before deploying, read "Production
  Build y Despliegue" in `README.md`.

## Data

- **Database**: PostgreSQL with PostGIS, pgvector and `btree_gist`, through async SQLAlchemy and `asyncpg`. The
  connection is `DATABASE_URL` in `.env`, **which today points to the shared Supabase database, also in
  development**. There is no disposable PostgreSQL with those extensions yet: when a change needs one to be tested, say
  so in the report.
- **Schema owner**: this repository creates every migration, including those for the website's tables. Jaime applies
  them, before deploying the code that needs them.
- **Write migrations by hand, never with `--autogenerate`.** The models cover only the bot's tables, so autogenerate and
  `alembic check` propose dropping the website's. Follow the name and the style of the latest file in
  `alembic/versions/`, and review both `upgrade()` and `downgrade()`. For a new enum value, follow
  `af4dcd1f9a17_add_values_to_orderstatus_enum.py`.
- **SSL certificate**: Alembic needs `certs/prod-ca-2021.crt`, which is not in git. If it is missing, download it from
  Supabase (Project Settings → Database → SSL Configuration). Do not set `DATABASE_SSL_REQUIRED=false` to get around it:
  that turns off the check.

## Contracts

- **API contract**: prefix `/api/v1`, from the `API_V1_STR` setting; there is no version folder. Each channel has
  `/whatsapp/webhook`, `/facebook/webhook` or `/telegram/webhook`. Meta and Telegram are the only callers, and nobody
  consumes the OpenAPI document.
- **Errors**: a webhook answers 200 even when processing fails, so the platform does not send the message again. The
  `GET` that verifies a webhook answers 403 when the token is wrong. No secret and no raw provider or database error goes
  in a response or a log.

## Domain rules an agent cannot deduce

- Prices, order state and payment decisions are deterministic. A language model may explain or classify, never decide
  them.
- The system prompt in use is the row in the `prompts` table, not the default text in the code.

## Delivery

- **Base branch**: `main`. **Remote host**: GitHub, `jaimeCervantes/hazlo-sano-bot`. The repository is public.
- **Deployment target**: container on Google Cloud Run. Jaime deploys.
- **Branches**: `feat/<feature>`, `fix/<bug>` or `chore/<task>`, created before the first change. One branch per roadmap.
  Stay on the current branch if it is already about the task, and keep changes you did not make.
- **Commits**: never commit, push, merge or open a pull request unless the user asks. Conventional Commits, with no
  `Co-Authored-By` or any other AI attribution, also in pull requests.
- **Working docs**: roadmap in `docs/features/<feature>.md` and log in `docs/features/<feature>-bitacora.md`, in Spanish.
  The log closes with `Recap` and `Próximos pasos (opciones)`.

- **Unattended runs**: allowed: plan label `planear`, approval label `aprobado`, approvers `jaimeCervantes`, runs act as `jaimeCervantes`, branch prefix `claude/`

