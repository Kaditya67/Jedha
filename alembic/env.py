"""Alembic environment configuration for async PostgreSQL.

Uses run_async() so migrations run on the same asyncpg driver the app uses.
Database URL is read from the sibling ``settings.py`` loaded by file path,
which keeps Alembic independent of the app's settings package and avoids the
name clash with the installed ``alembic`` package (this directory is also
called ``alembic``).
"""

import asyncio
import importlib.util
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.database import Base

# Load ./settings.py by path so we never import ``alembic.settings``
# (the installed Alembic package shadows this directory).
_settings_path = Path(__file__).resolve().parent / "settings.py"
_spec = importlib.util.spec_from_file_location("alembic_local_settings", _settings_path)
_settings = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_settings)
get_database_url = _settings.get_database_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

section = config.config_ini_section
config.set_section_option(section, "sqlalchemy.url", get_database_url())

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(
        connection=connection, target_metadata=target_metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = get_database_url()

    connectable = async_engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
