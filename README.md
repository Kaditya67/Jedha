# Jedha

> *A desert moon of pilgrims, kyber light, and the quiet weight of judgment.*

Jedha is an AI health and nutrition gateway — a service that weighs food
products against a person's allergens, dietary vows, and medical limits, and
answers one question: **is this good for me?** Built on a production-minded
FastAPI foundation with settings management, structured logging, async database
pooling, JWT authentication, Celery workers, RabbitMQ pub/sub, caching, rate
limiting, and a multi-key Gemini pipeline.

The full story behind the name and the architecture lives in
[`docs/PROJECT.md`](docs/PROJECT.md).

## What's Included
- Lifespan-based startup/shutdown
- Pydantic Settings (`pydantic-settings`) with `.env` support
- Async PostgreSQL with SQLAlchemy (`sqlalchemy[asyncio]`) and `asyncpg` driver
- Structured logging via Loguru with file rotation
- Centralized error handling with security-conscious responses
- Security headers middleware (HSTS, XFO, nosniff, Referrer-Policy, Permissions-Policy)
- GZip response compression
- Health check endpoints (app, db, server; celery/rabbitmq/graphql in dev only)
- Alembic migrations with async PostgreSQL (asyncpg)
- JWT authentication with external token validation (Coruscant/Dantooine)
- API key/secret authentication
- Stateless TokenUser model (no DB backing)
- Permission classes (AllowAny, AllowAuthenticated, AllowStaff, AllowSuperuser)
- In-memory caching with TTL (swappable to Redis)
- Rate limiting on auth failures
- Celery worker and beat configuration
- RabbitMQ pub/sub with sync (pika) and async (aio-pika) clients
- Event envelope for standardized message format
- Topic-based message handler registry

## Requirements
- Python 3.14+
- `pipenv`

## Quick Start
```bash
cd fastapi_template
pipenv install
pipenv run uvicorn app.main:app --reload
```

## Pre-commit
```bash
pipenv run pre-commit install
pipenv run pre-commit run --all-files
```

## Environment
Copy `.env.example` to `.env` and adjust values as needed.

### Required
- `APP_ENV` (`dev`, `prod`, `test`)
- `DATABASE_URL` (e.g. `postgresql+asyncpg://postgres:postgres@localhost/postgres`)
- `SECRET_KEY`

### Authentication
- `CORUSCANT_URL` — external auth server for employee tokens
- `DANTOOINE_URL` — external auth server for user tokens

### Cache
- `CACHE_BACKEND` — `memory` (default) or `redis`
- `REDIS_URL` — Redis connection string (when using redis backend)

### RabbitMQ & Celery
- `RABBITMQ_HOST`, `RABBITMQ_PORT`, `RABBITMQ_USER`, `RABBITMQ_PASSWORD`, `RABBITMQ_VHOST`, `RABBITMQ_QUEUE`, `RABBITMQ_SSL`
- `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_TASK_ALWAYS_EAGER`

### Pub/Sub
- `PUB_SUB_EXCHANGE`, `PUB_SUB_PRODUCER`, `PUB_SUB_EVENT_VERSION`

## Running Services

### API Server
```bash
pipenv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

### Celery Worker
```bash
pipenv run celery -A app.celery_worker_app worker -l INFO
```

### Celery Beat
```bash
pipenv run celery -A app.celery_beat_app beat -l INFO
```

### Pub/Sub Consumer
```bash
pipenv run python -m app.pub_sub
```

## Docker

```bash
# Start all services (Postgres + RabbitMQ + API + worker + beat + pubsub)
docker compose up -d

# Build without running
docker compose build

# Run tests
docker compose run --rm api python -m pytest -v --asyncio-mode=auto
```

## Bare-Metal Deployment

Systemd + nginx configs live in `config/` for manual/bare-metal deployment (no Docker):

| File | Purpose |
|------|---------|
| `config/app name-server.service` | Runs the API via gunicorn (`uvicorn.workers.UvicornWorker`) |
| `config/app name-celery.service` | Celery worker |
| `config/app name-celerybeat.service` | Celery beat scheduler |
| `config/app name-pub_sub.service` | RabbitMQ pub/sub consumer |
| `config/gunicorn_conf.py` | Gunicorn settings (socket bind, workers, timeouts, logs) |
| `config/server.conf` | Server env overrides (sourced via `EnvironmentFile=`) |
| `config/celery.conf` | Celery env overrides (concurrency, pool, time limits, logs) |
| `config/app_name.nginx` | nginx reverse proxy (security headers, gzip, rate limiting, health bypass) |

### Setup
1. Deploy code to `/var/www/server/<app name>/` (replace `<app name>` in all files)
2. Create a virtualenv and install: `pipenv install --system --deploy`
3. Copy `prod.env` from the server secrets with real `DATABASE_URL`/`SECRET_KEY`
4. Create the logs dir: `mkdir -p logs`
5. Copy nginx config to `/etc/nginx/sites-available/` and symlink into `sites-enabled`, adjust `server_name`
6. Enable and start services:
   ```bash
   sudo systemctl enable --now /var/www/server/<app name>/config/app\ name-server.service
   sudo systemctl enable --now /var/www/server/<app name>/config/app\ name-celery.service
   sudo systemctl enable --now /var/www/server/<app name>/config/app\ name-celerybeat.service
   sudo systemctl enable --now /var/www/server/<app name>/config/app\ name-pub_sub.service
   ```
7. Run migrations: `alembic upgrade head`

## CI/CD

GitLab CI pipeline (`.gitlab-ci.yml`):

| Stage | What runs |
|-------|-----------|
| `security_checks` | SAST, Secret Detection, IaC scanning (GitLab templates) |
| `test` | Ruff lint, ruff format check, bandit security scan, pytest |
| `build` | Docker image build & push to registry |
| `deploy` | Manual SSH deploy with docker-compose (main only) |

Test jobs run on merge requests and the default branch. Services: PostgreSQL 18, RabbitMQ 4.1. Python image: `amanskywalker/python-pipenv:3.14` (via CI dependency proxy).

## Database Migrations

Alembic is configured with async PostgreSQL support. It reads `DATABASE_URL` directly from `.env` via `alembic/settings.py` — no app dependencies required.

### Commands

```bash
# Create a new migration (autogenerate from model changes)
pipenv run alembic revision --autogenerate -m "description of change"

# Apply all pending migrations
pipenv run alembic upgrade head

# Rollback one step
pipenv run alembic downgrade -1

# View migration history
pipenv run alembic history

# Show current revision
pipenv run alembic current
```

### Workflow

1. Define/modify models in `app/models/` (import `Base` from `app.core.database`)
2. Run `alembic revision --autogenerate -m "what changed"` — Alembic compares model metadata against the DB and generates a migration script
3. Review the generated script in `alembic/versions/`
4. Run `alembic upgrade head` to apply

### Important

- `Base.metadata.create_all` only runs when `debug=True` (dev). In production, all schema changes **must** go through Alembic migrations.
- The GitHub repo includes migration scripts — never delete old migrations on shared environments.
- For rollbacks, write a proper `downgrade()` in each migration script. Autogenerate handles simple cases; review manual for column drops or data migrations.

## Authentication

### Headers
- **JWT**: `Authorization: Bearer <token>` or `Authorization: JWT <token>`
- **API Key/Secret**: `API-Key: <key>`, `API-Secret: <secret>`

### Flow
1. Token is checked for expiry and JWT structure (no signature verification needed)
2. Token is validated against the external auth server (`/v2/auth/token/verify/` or `/v1/user/token/verify/`)
3. Validated results are cached for 5 minutes; rejected tokens are cached for 2 minutes
4. API key/secret pairs are validated against `/v2/application/validate/pair/` and cached for 5 minutes
5. Employee tokens fetch user data from the Coruscant GraphQL endpoint, cached for 5 minutes
6. Auth failure rate limiting: 10 attempts per 60 seconds per IP

### Usage in routes
```python
from fastapi import APIRouter, Depends
from app.users.dependencies import CurrentUser, AuthenticatedUser, RequirePermissions
from app.users.permissions import AllowStaff

router = APIRouter()

@router.get("/me")
async def get_me(user: CurrentUser): ...

@router.get("/protected")
async def protected(user: AuthenticatedUser): ...

@router.get("/admin")
async def admin(user: Depends(RequirePermissions(AllowStaff))): ...
```

## Health Endpoints
All under `/api/health/`:
- `GET /` — basic health
- `GET /db/` — database connectivity
- `GET /server/` — server health
- `GET /celery/` — dev only; Celery broker connectivity
- `GET /rabbitmq/` — dev only; RabbitMQ connectivity
- `GET /graphql/` — dev only; GraphQL status

In production, dev-only endpoints return 404 (not registered).

## Project Structure
```
app/
├── main.py                      # App factory, middleware, router wiring
alembic/
├── env.py                       # Async migration runner
├── settings.py                  # Alembic-specific DB URL (no app deps)
├── script.py.mako               # Revision template
└── versions/                    # Migration scripts
alembic.ini                      # Alembic config
Dockerfile                       # Production container build
docker-compose.yml               # Local dev orchestration
.gitlab-ci.yml                   # CI pipeline (security, test, build, deploy)
├── celery_app.py                # Base Celery app configuration
├── celery_worker_app.py         # Celery worker entry point
├── celery_beat_app.py           # Celery beat entry point
├── tasks.py                     # Celery task definitions
├── core/
│   ├── cache.py                 # In-memory cache with TTL (Redis-ready)
│   ├── rate_limit.py            # In-memory sliding window rate limiter
│   ├── middleware.py             # Security headers middleware
│   ├── events.py                # Lifespan setup and SQLAlchemy async engine
│   ├── database.py              # SQLAlchemy Base and async session dependency
│   ├── logging.py               # Logging configuration
│   ├── errors.py                # Error handlers
│   ├── urls.py                  # API router entry
│   ├── config.py                # Settings factory
│   └── settings/
│       ├── base.py              # Base settings
│       ├── app.py               # All settings (DB, Celery, RabbitMQ, Auth, Cache, Pub/Sub)
│       ├── development.py       # Dev overrides
│       ├── production.py        # Prod overrides (extra="forbid")
│       └── test.py              # Test overrides
├── health/
│   └── views.py                 # Health check endpoints (dev-only infra checks)
├── users/
│   ├── models.py                # TokenUser dataclass + AnonymousUser
│   ├── authentication.py        # JWT/API-key auth, token validation, caching
│   ├── permissions.py           # Permission classes
│   └── dependencies.py          # FastAPI DI: CurrentUser, AuthenticatedUser
└── pub_sub/
    ├── __init__.py              # Lazy factory for clients and handler
    ├── main.py                  # Sync RabbitMQ client (pika)
    ├── async_client.py          # Async RabbitMQ client (aio-pika)
    ├── envelope.py              # Event envelope builder
    ├── handler.py               # Topic-based handler registry
    └── __main__.py              # Pub/Sub consumer entry point
```

## Notes
- DB engine stored on `app.state.db_engine`, opened/closed in lifespan.
- Use `get_db` for SQLAlchemy async sessions in routes.
- Pool settings: `pool_pre_ping=True`, `pool_timeout=30`, `max_overflow=10`.
- Celery config is applied explicitly via `app.conf.update(...)` not `config_from_object`.
- CORS with `allow_origins=["*"]` disables credentials (per spec).
- Production settings use `extra="forbid"` to catch env var typos.
- Pub/Sub topic handlers registered with `@topic_handler` decorator.
- Open paths (health, docs) skip authentication automatically.
