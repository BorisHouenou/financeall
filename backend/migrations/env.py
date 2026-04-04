"""Alembic environment — async SQLAlchemy engine."""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy import pool

# ---------------------------------------------------------------------------
# Alembic Config object (access to values in alembic.ini)
# ---------------------------------------------------------------------------
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ---------------------------------------------------------------------------
# Pull the database URL from the environment so it is never hard-coded.
# The value in alembic.ini acts as a fallback for CLI invocations outside
# Docker; inside Docker the DATABASE_URL env var always wins.
# ---------------------------------------------------------------------------
database_url = os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")

if not database_url:
    raise RuntimeError(
        "DATABASE_URL environment variable is not set and sqlalchemy.url is not "
        "configured in alembic.ini."
    )

config.set_main_option("sqlalchemy.url", database_url)

# ---------------------------------------------------------------------------
# Import the metadata from the app so Alembic can auto-generate migrations.
# If the app models aren't importable yet (e.g. during first-time setup),
# fall free to leave target_metadata as None — manual migrations still work.
# ---------------------------------------------------------------------------
try:
    from financeall.db import Base  # noqa: F401 — triggers model registration
    # Import all models to register them with Base.metadata
    import financeall.models.investor   # noqa: F401
    import financeall.models.bond       # noqa: F401
    import financeall.models.property   # noqa: F401
    import financeall.models.order      # noqa: F401
    import financeall.models.transaction  # noqa: F401

    target_metadata = Base.metadata
except ImportError:
    target_metadata = None


# ---------------------------------------------------------------------------
# Run migrations in "offline" mode
# ---------------------------------------------------------------------------
def run_migrations_offline() -> None:
    """Emit SQL to stdout without a live DB connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Run migrations in "online" (async) mode
# ---------------------------------------------------------------------------
def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and run migrations within a connection."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
