# fastapi_template

FastAPI microservice template with async SQLAlchemy, JWT auth, Celery, RabbitMQ pub/sub, caching, and rate limiting.

## Getting Started
```bash
cp .env.example .env
pipenv install
pipenv run uvicorn app.main:app --reload
```
Settings are environment-specific Pydantic classes under `app/core/settings/`. Select one via `APP_ENV` env var (`dev`, `prod`, `test`).

## Commands
All the commands can be found under .vscode/tasks.json

## Architecture
- `app/core/` — shared infrastructure: settings, logging, database, errors, cache, rate limiting, pagination, middleware, repository
- `app/health/` — health check endpoints (`/api/health/`; celery/rabbitmq/graphql registered only when `debug=True`)
- `app/users/` — stateless auth: TokenUser dataclass, JWT multi-issuer (Coruscant for employees, Dantooine for users) + API Key/Secret, permission classes, FastAPI DI dependencies
- `app/pub_sub/` — RabbitMQ pub/sub with sync (pika) and async (aio-pika) clients, event envelope, topic handler registry
- `app/celery_app.py` + `celery_worker_app.py` + `celery_beat_app.py` — Celery worker/beat entry points
- `alembic/` — async migrations; reads `DATABASE_URL` from `.env` via its own `settings.py` (no app imports)
- API routes registered under `settings.api_prefix` (default `/api`)

## Conventions
- Python 3.14, Pipenv for dependencies
- **Async-first**: `async def` everywhere, `httpx` (not `requests`) for HTTP calls, `asyncpg` for PostgreSQL, `aio-pika` for RabbitMQ
- Import style: standard library, then third-party, then local
- Code quality enforced by pre-commit (ruff, black, pylint, bandit, autoflake, pyupgrade) — see `.pre-commit-config.yaml`
- DB engine lives on `app.state.db_engine`, opened/closed via the lifespan in `app/core/events.py`
- Use `get_db` (from `app.core.database`) for async SQLAlchemy sessions in routes
- Pool settings: `pool_pre_ping=True`, `pool_timeout=30`, `max_overflow=10`; `Base.metadata.create_all` runs only in debug mode
- Auth: stateless `TokenUser`, no DB backing; token validated against external auth servers and cached (5 min valid, 2 min rejected)
- Use permission classes (`AllowAny`, `AllowAuthenticated`, `AllowStaff`, `AllowSuperuser`, `AllowRole`) and pre-built deps `CurrentUser`/`AuthenticatedUser` from `app.users.dependencies`
- CORS with `allow_origins=["*"]` disables credentials (per spec)
- Production settings use `extra="forbid"` to catch env var typos
- Celery config applied explicitly via `app.conf.update(...)`, not `config_from_object`
- Pub/Sub topic handlers registered with the `@topic_handler` decorator in `app/pub_sub/handler.py`

## FastAPI Module Template
When creating a new module, follow the existing pattern:
- Package directory under `app/` with `views.py` (routes) and `models.py` (Pydantic/SQLAlchemy models) as appropriate
- Route handlers are `async def`; inject dependencies via `Depends(...)`
- Register a new `APIRouter` in `app/core/urls.py`
- Auth-protected routes use `CurrentUser`, `AuthenticatedUser`, or `Depends(RequirePermissions(...))`
- Use `BaseRepository`/`TimestampMixin` from `app/core/repository.py` and pagination utilities from `app/core/pagination.py` for DB access

## AI Agent Context
Context and change history lives in `ai_agents/AGENTS_CONTEXT.md` (gitignored). Update it when making architectural decisions or changes that an agent should know about.

Chat session transcripts are saved to `ai_agents/chats/` (gitignored). Always save a transcript at the end of every session with a descriptive filename.

At the start of a new task, first read `ai_agents/AGENTS_CONTEXT.md` and scan `ai_agents/chats/` for relevant past transcripts matching the problem domain. Load and review the most relevant ones to pick up prior context and avoid repeating past work.
