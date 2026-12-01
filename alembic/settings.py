"""Alembic configuration — reads DATABASE_URL from .env directly.

This avoids importing app.core.config (which loads Celery, RabbitMQ, etc.)
and keeps Alembic lightweight.
"""

import os
import re
from functools import lru_cache

from dotenv import load_dotenv

app_env = os.getenv("APP_ENV", "dev")
if app_env == "prod":
    load_dotenv("prod.env")
elif app_env == "test":
    load_dotenv("test.env")
else:
    load_dotenv()


@lru_cache
def get_database_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Copy .env.example to .env and set DATABASE_URL."
        )
    return url


@lru_cache
def get_sync_database_url() -> str:
    """Return a sync-compatible URL for Alembic offline migrations.

    Alembic's default runner is sync. We override it in env.py with
    run_async(), but this utility is here in case you need the sync URL
    for other tooling.
    """
    url = get_database_url()
    return re.sub(r"\+asyncpg", "", url)
