---
name: django-conventions
description: Project conventions for fast-django-template including code style, import ordering, app structure, GraphQL patterns, and authentication
compatibility: opencode
metadata:
  audience: developers
  project: fast-django-template
---

## Python & Django Conventions
- Python 3.14, Pipenv for dependency management
- Comments in code, if required add examples too to make human understand things quickly
- Imports: standard library first, then Django, then third-party, then local (each group separated by blank line)
- All models use `BigAutoField` as default (`DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"`)
- Custom user model at `users.models.User` (`AUTH_USER_MODEL = "users.User"`)
- Use `server/models.py` BaseModel (abstract model with `created_at` and `updated_at`) where appropriate

## Async Coding
- **Async-first**: Use `async def` for views (Django 6.0 fully supports async views)
- **HTTP calls**: Use `httpx` (not `requests`) — supports both sync (`httpx.Client`) and async (`httpx.AsyncClient`)
- **Blocking operations**: Wrap sync calls with `sync_to_async` from `asgiref.sync` inside async views
- **ORM queries**: Use `database_sync_to_async` from `asgiref.sync` for DB access in async context
- **RabbitMQ**: Use `aio-pika` for async pub/sub (`server/pub_sub/async_client.py`), keep pika for background consumers
- **GraphQL**: graphene-django doesn't support async resolvers yet — wrap the view with `sync_to_async` (see `server/urls.py:AsyncGraphQLView`)
- **Reference**: `healthcheck/views.py` for async DRF views, `users/authentication.py` for httpx pattern

## App Structure
Each app should have:
- `apps.py` with `verbose_name`
- `models.py` (use `BaseModel` from `server.models` for audit fields)
- `admin.py` registration
- `schema/__init__.py`, `schema/node.py`,`schema/query.py`, `schema/mutation.py`, `schema/subscription.py` for GraphQL
- `urls/v1.py` and `views/v1.py` for REST endpoints (versioned)
- Register in `server/settings/components/base.py` INSTALLED_APPS (custom apps prepended before django apps)

## GraphQL Patterns
- **Follow `ai_agents/specs/graphql_standards.md`** — the authoritative GraphQL
  coding standard for queries and mutations in every app.
- graphene-django with **relay-style** nodes (`graphene.relay.Node` interface).
- **Queries**: single record via `graphene.relay.Node.Field(NodeType)`; lists via
  `OrderedDjangoFilterConnectionField(NodeType, filterset_class=..., orderBy=...)`
  imported from **`server.graphene_overrides`** (NOT `graphene_django.filter` —
  the built-in was removed in graphene-django ≥3).
- **FilterSets**: `django_filters.FilterSet` with explicit `fields` lookups
  (never `"__all__"`); global `search` uses `server.utils.search` with weighted
  fields, e.g. `search(queryset, value, fields=[("name", "A"), ("description", "B")])`.
- **Mutations**: `graphene.relay.ClientIDMutation` (or `DjangoModelFormMutation`
  for thin model-form wraps) in `<app>/schema/mutation.py`.
- All queries filter by `company` (if available in the model) for multi-tenant
  data isolation — prefer `CompanyDjangoObjectType`/`CompanyDjangoObjectTypeWithFilter`
  from `server.graphene_overrides`, or explicit tenant-scoped `get_queryset`.
- Permissions: graphene-permissions style `Allow*` classes from
  `users/permission/graphql/permission.py` (composable with `&`/`|`/`~`).
- Root schema in `server/schema.py` — register new Query/Mutation/Subscription types there
- Each app's schema lives in `app_name/schema/` directory (`node.py`, `filters.py`,
  `query.py`, `mutation.py`, `subscription.py`, `__init__.py`)

## REST Patterns
- DRF with drf-spectacular for OpenAPI docs
- Endpoints versioned as `v1` in `urls/v1.py` and `views/v1.py`
- Auth uses custom authentication classes from `users/authentication.py`

## Error Handling — Consistent Error Codes (GraphQL + REST)
All API errors (both GraphQL and REST) must use machine-readable error codes from `server/errors/error_codes.json` so the frontend can handle errors programmatically in production.

### Pattern
- Raise errors with a `code` parameter matching a key in `error_codes.json`
- The code maps to a user-friendly message in `error_codes.json`
- In development (`settings.DEV = True`): return the raw developer message
- In production (`settings.DEV = False`): return the user-friendly message from the JSON file, fallback to `"Internal Server Error"` for unknown codes
- Unhandled exceptions (no recognized code) must be logged server-side and return a generic message

### GraphQL
- Use `LogGraphQlError` (from `server.errors`) with `code=` and optional `extensions=`
- Example: `raise LogGraphQlError("User not found", code="NOT_FOUND")`
- The custom `format_error()` formatter is wired in `server/urls.py:DRFAuthenticateGraphQLView`

### REST
- Create a custom DRF exception handler in `server/errors/rest_handler.py` and register it in `REST_FRAMEWORK["EXCEPTION_HANDLER"]`
- Define `LogRestApiError` (or similar) — a DRF `APIException` subclass that accepts `code=` and optional `detail=`
  - In dev: `detail` is the raw developer message
  - In production: `detail` is the user-friendly message from `error_codes.json`
- Response format must always be: `{"code": "ERROR_CODE", "message": "User-friendly message"}`
- For DRF built-in exceptions (ValidationError, AuthenticationFailed, etc.), map HTTP status to appropriate error codes in the handler
- Example usage in views:
  ```python
  raise LogRestApiError("User not found", code="NOT_FOUND")
  ```
- Unhandled exceptions must be logged and return `{"code": "INTERNAL_ERROR", "message": "Internal Server Error"}`

### Defensive Coding — Never Leak 500s to Users
- Every view/resolver must catch exceptions from business logic and never let raw 500 errors reach the user
- Wrap external calls (DB, HTTP, queues, file I/O) in try/except blocks
- Log the full traceback server-side with `logger.exception()` so developers can debug
- Raise a typed error code exception (`LogGraphQlError` / `LogRestApiError`) instead of letting the exception propagate
- **Bad** (leaks 500 + potentially sensitive data):
  ```python
  def get_user(self, id):
      return User.objects.get(id=id)  # raises User.DoesNotExist → 500
  ```
- **Good** (catches + re-raises with error code):
  ```python
  def get_user(self, id):
      try:
          return User.objects.get(id=id)
      except User.DoesNotExist:
          logger.exception("User not found: %s", id)
          raise LogGraphQlError("User not found", code="NOT_FOUND")
  ```
- The same pattern applies for all unexpected errors — catch the generic `Exception`, log it, and raise a safe error-code exception:
  ```python
  try:
      result = some_service.call()
  except Exception:
      logger.exception("Failed to call some_service")
      raise LogGraphQlError("Operation failed", code="DEPENDENCY_ERROR")
  ```

## Authentication
- JWT multi-issuer: "dantooine" (end users), "coruscant" (employees)
- API Key/Secret fallback for machine-to-machine
- Uses `graphql_jwt.backends.JSONWebTokenBackend` and custom DRF auth

## Settings
- django-split-settings with `components/` (base, celery, graphene, pub_sub, rest, test) and `environments/` (local, staging, production, test)
- Selected via `DJANGO_ENV` env var
- `server/settings/__init__.py` is the entry point

## Testing
- Standard Django TestCase + pytest-style assertions
- Run: `DJANGO_ENV=local pipenv run python -Wa manage.py test --noinput --verbosity 2 --failfast --debug-sql`
- Use `--debug-sql` flag for SQL query debugging
- Tests live in each app's `tests.py` or `tests/` directory

## Code Quality
- pre-commit hooks: ruff (format + check), black, pylint, bandit, autoflake, pyupgrade
