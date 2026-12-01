# AGENTS_CONTEXT

Last updated: 2026-08-03

## Production-readiness hardening (session 2026-08-03)

### Changes made
- Regenerated `Pipfile.lock` after adding `gunicorn` and `httpx` http2 extras; `pipenv verify` passes so `pipenv install --deploy` in Dockerfile/CI won't fail.
- `app/users/authentication.py`:
  - `_httpx_client` is now lazy via `get_httpx_client()` + `close_httpx_client()` (was a module-level client that was never closed). Closed on app shutdown.
  - `quick_jwt_check()` now passes `algorithms=["HS256"]` (was omitted; consistent with `get_user_from_token`, future-proofs against PyJWT deprecation).
- `app/core/middleware.py` (`ResponseCacheMiddleware`): fixed a real ASGI bug — the `http.response.start` message fell through to `await send(message)` and was sent immediately, then sent AGAIN with the ETag after the body completed (two start messages = protocol violation, visible to clients). Also, intermediate streaming body chunks were forwarded immediately and then the full body re-sent. Now start is buffered and sent once (with ETag if applicable) after the full body is assembled; intermediate chunks are not forwarded.
- `app/core/rate_limit.py` (`RateLimiter.check`): previously never removed keys once all timestamps expired, so keys accumulated forever under sustained auth failures (memory growth). Now empty keys are popped.
- `app/core/events.py`: lifespan shutdown now also calls `close_httpx_client()`.
- `app/tests/test_authentication.py`: patched mocks target `get_httpx_client` (returning a mock client) instead of the old module-level `_httpx_client.post`, since the client is now lazy.

### Verification
- `ruff check app/`, `ruff format --check app/` pass.
- `bandit -r app/ -x app/tests/` pass.
- `APP_ENV=test python -m pytest --asyncio-mode=auto`: 77 passed.
- `APP_ENV=prod python -c "from app.main import app"` boots.
- NOTE: tests must run with `--asyncio-mode=auto` (pytest-asyncio strict mode by default; CI already passes this flag).

### Deferred candidates
These are documented in `docs/ROADMAP.md` (ETag/If-None-Match, cached sessionmaker, Celery at-least-once tuning, shared cache/rate-limiter). Not needed today; revisit under real traffic or if scaling gunicorn workers.

### Docs disabled in prod (2026-08-03)
- `app/core/settings/production.py` overrides `docs_url`/`redoc_url`/`openapi_url` to `None`, so `/docs`, `/redoc`, `/openapi.json` are not registered under `APP_ENV=prod`.
- Gotcha: `pipenv run` loads `.env` and its values OVERRIDE shell-exported vars (e.g. `APP_ENV=prod pipenv run ...` still resolves APP_ENV=dev from `.env`). To boot with real prod settings locally, use the venv python directly: `APP_ENV=prod $(pipenv --venv)/bin/python ...` plus a temp `prod.env`.

### Key gotchas / decisions
- Middleware stack order: GZip is INNERMOST (closest to router), then ResponseCache, CORS, SecurityHeaders, ServerError. Because GZip buffers its own start and mutates headers in place before forwarding, ResponseCache can safely re-send the same message object later.
- `ResponseCacheMiddleware` buffers the full body in memory for GET/HEAD on whitelisted statuses (200/201/204); this is a template trade-off, not suitable for huge streaming payloads.

---

## Generic AI Endpoint Architectural Plan (session 2026-10-03)

### Context & Goal
Designed a single, unified dynamic gateway endpoint `POST /api/v1/ai/process` where upstream clients can pass the `prompt`, `specialization` (system instructions), `context` (JSON), and `output_format` (static Pydantic model name or raw dynamic JSON schema) to process generic AI requests using structured outputs.

### Key Architectural Decisions
- **Dynamic Response Schema Mapping:** Supports both lookup-based static Pydantic schemas (via a global `SCHEMA_REGISTRY`) and raw, runtime-passed JSON schemas that feed directly into Gemini's `response_schema` parameter.
- **Failover & Key Rotation Integration:** The generic endpoint utilizes the existing `CentralAIService` round-robin API key rotation and model pool fallback.
- **Traceability:** Full inputs, prompts, outputs, latency, and keys are logged per-request to `ai_transaction_audits`.
- **Stateless Operation:** Confirmed Gemini `generate_content` is 100% stateless; no active context purging is required.

### File Created
- Proposed detailed blueprint is stored in: `GENERIC_AI_ENDPOINT_PLAN.md`

