import os

# -- Binding -------------------------------------------------------------------
# Use TCP for Docker/nginx proxy, or Unix socket for direct nginx proxy.
# Override via GUNICORN_BIND env var.
bind = os.getenv("GUNICORN_BIND", "unix:/var/www/server/<app name>/gunicorn.sock")

# -- Worker Options ------------------------------------------------------------
# https://docs.gunicorn.org/en/stable/settings.html#worker-processes
# from multiprocessing import cpu_count
# workers = cpu_count() + 1
workers = int(os.getenv("GUNICORN_WORKERS", "1"))
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "uvicorn.workers.UvicornWorker")

# Recycle workers after N requests to prevent memory leaks
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "100"))

# -- Timeouts ------------------------------------------------------------------
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# -- Logging -------------------------------------------------------------------
# Use "info" for production; override via env for debugging.
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
accesslog = os.getenv(
    "GUNICORN_ACCESS_LOG", "/var/www/server/<app name>/logs/access.log"
)
errorlog = os.getenv("GUNICORN_ERROR_LOG", "/var/www/server/<app name>/logs/error.log")
