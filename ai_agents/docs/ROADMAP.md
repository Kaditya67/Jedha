# Production / Performance Roadmap — deferred candidates

Status: **Draft**. These are improvements identified during the production-readiness
audit (2026-08-03) that are **not required today** but should be reconsidered once the service is under real traffic. Each item includes the problem, the proposed change, files affected, and a suggested priority. No code changes here — this is a planning doc.

---

## 1. ETag / If-None-Match handling (conditional GET)

### Problem
`ResponseCacheMiddleware` (`app/core/middleware.py`) currently computes an `ETag`
(sha256 of the response body, truncated to 32 hex chars) and adds it to responses,
but it **never checks the incoming `If-None-Match`/`If-Match` headers**. As a result:

- The ETag carries no real benefit — clients can't use it for conditional requests.
- Cache revalidation round-trips are wasted: the server always re-generates and
  re-sends the full body even when nothing changed.

### Proposed change
In the `ResponseCacheMiddleware.__call__` (inside `send_with_cache`), before the body
is finalized, read the request `If-None-Match` header from `scope["headers"]`.

- When the computed ETag matches `If-None-Match`, rewrite the response to:
  - status `304 Not Modified`,
  - drop the body,
  - keep the `etag`, `cache-control`, `vary` headers.
- Must still assemble the full body first (it does today), so the 304 decision is O(body).
  An optional shortcut: store a map of `url -> (etag, mtime)` to answer 304 without
  generating the body, but that adds a memory structure and invalidation concerns —
  not recommended at template stage.

### Caveats
- 304 responses must not include a body; ensure `send` emits `http.response.start`
  with `status=304` and an empty `http.response.body`.
- 304 is in the same class of "no body" semantics — keep the existing status whitelist
  (`WHITELIST_STATUSES = {200, 201, 204}`) handling intact.
- Only applies to the `GET`/`HEAD` path where the middleware is active.

### Files
- `app/core/middleware.py` — `ResponseCacheMiddleware`
- `app/tests/test_middleware.py` (new) — unit test: match → 304 + no body; mismatch → 200 + full body; no header → 200.

### Priority: Medium

---

## 2. Cache the `async_sessionmaker` in `get_db`

### Problem
`get_db` calls `get_sessionmaker(engine)` **on every request** (`app/core/database.py:10,21`),
which constructs a new `async_sessionmaker` each time. Per-request allocation is cheap but
wasteful, and it makes the engine→sessionmaker relationship implicit.

### Proposed change
Build the sessionmaker once at startup alongside the engine and store it on `app.state`:

- In `app/core/events.py:connect_to_db`, after creating the engine:
  `app.state.sessionmaker = get_sessionmaker(engine)`.
- In `get_db`, read `request.app.state.sessionmaker` (falling back to constructing it, or
  raising the same `RuntimeError` as today when unset).
- Keep `get_sessionmaker` as the single factory.

### Caveats
- `expire_on_commit=False` must be preserved (matches current behavior).
- Tests currently override `app.state.db_engine = None`; add the equivalent
  `sessionmaker` override in `app/tests/conftest.py` so the `get_db` path is coherent.

### Files
- `app/core/database.py`
- `app/core/events.py`
- `app/tests/conftest.py`

### Priority: Low (micro-optimization, strictly optional)

---

## 3. Celery at-least-once tuning (`task_acks_late` / `worker_prefetch_multiplier`)

### Problem
`app/celery_app.py` sets broker/backend/retry basics but **no reliability or prefetch
tuning**. Defaults: `task_acks_late=False` (task acked *before* it runs, so a worker crash
mid-task loses the message) and `worker_prefetch_multiplier` high (a worker fetches many
messages at once, risking redelivery storms and unfair distribution).

### Proposed change
When exactly-once is not possible (postgres isn't a queue), make delivery at-least-once by
adding to the `app.conf.update(...)` block:

```python
app.conf.update(
    ...
    task_acks_late=True,                 # ack after the task completes
    worker_prefetch_multiplier=1,        # fetch one message at a time
    task_reject_on_worker_lost=True,     # reject if worker is killed mid-task
    task_acks_on_failure_or_timeout=False,
)
```

### Caveats
- `task_acks_late=True` + `task_reject_on_worker_lost=True` means a task killed
  mid-run is redelivered — the consumer must be **idempotent**. Audit `app/tasks.py`
  (`publish_event`) and any future consumers for duplicate-safe behavior.
- Cannot be applied per-task with this global block; fine, since all current tasks share
  the same semantics.
- `worker_prefetch_multiplier=1` trades a little throughput for more even, safer
  distribution.

### Files
- `app/celery_app.py`
- `app/tasks.py` (verify/really enforce idempotency of the pub/sub publish)

### Priority: Medium

---

## 4. Per-process `InMemoryCache` + `RateLimiter` under multi-worker gunicorn

### Problem
`app/core/cache.py` and `app/core/rate_limit.py` keep state **in a single process's memory**.
The bare-metal deployment (`config/app name-server.service` → gunicorn) can run **multiple
workers**, so:
- Each worker has its own cache → duplicate auth-server round-trips and inconsistent
  negative caching.
- Each worker has its own rate-limit buckets → the global limit is effectively multiplied
  by the worker count, weakening brute-force protection.

### Options
1. **Shared store (recommended when needed):** back cache and rate-limiting with Redis
   (optionally the same instance as the Celery broker). Requires adding a Redis dependency
   and a thin async client. This is the "correct" fix and also enables horizontal scaling.
2. **Pin workers & accept per-process state (zero-code, fine at template scale):** run
   `gunicorn -w 1` (one worker) so in-proc state === global state. Loses concurrency within
   a host but preserves existing behavior.
3. **Keep in-proc but bounded (low effort):** cap cache size with an LRU eviction and add a
   periodic sweep to `RateLimiter` (e.g., delete keys idle beyond N * window). Mitigates
   memory growth but not cross-worker inconsistency.

### Recommendation
Leave as-is until either (a) traffic/scale demands it, or (b) you deploy >1 worker. The
current `Dockerfile`/`docker-compose.yml` start uvicorn (single process by default), so
today this is not a real issue — it only bites when you scale workers.

### Files (if implemented)
- `app/core/cache.py`, `app/core/rate_limit.py`
- `app/core/settings/` for Redis URL config
- `config/` gunicorn command for worker count

### Priority: Low now, High if you introduce `-w N` gunicorn workers.

---

## Cross-cutting notes
- Most of these are pure **optimization**; nothing here is a blocker for deployment.
- If you take on #3 or #4, add tests/interdependencies and update `ai_agents/AGENTS_CONTEXT.md`.
