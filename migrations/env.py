"""Alembic environment. WP-2.

Reads the connection string from the environment, never from alembic.ini.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

from app.db import build_engine, metadata
from ingest.common import get_config

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = metadata


def _database_url() -> str:
    # -x url=... overrides the environment, so tests can migrate a scratch
    # database without touching .env.
    override = context.get_x_argument(as_dictionary=True).get("url")
    if override:
        return override
    return get_config().postgres_database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(_database_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
