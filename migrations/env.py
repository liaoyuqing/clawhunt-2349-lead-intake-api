"""Alembic environment for the inbound lead intake service.

The database URL is read from the INBOUND_DATABASE_URL environment variable so
that no connection string or credential is ever committed. Target metadata is
the shared declarative Base, so autogenerate stays in sync with the ORM models.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

# Make the repository root importable so "app.models" resolves when Alembic is
# launched from any working directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    url = os.environ.get("INBOUND_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "INBOUND_DATABASE_URL is not set. Export it before running alembic, "
            "e.g. a PostgreSQL 16 connection string for a real migration run."
        )
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_database_url(), poolclass=pool.NullPool, future=True)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
