"""
env.py — How Alembic connects to the database when running migrations.

Called by: the `alembic` command (upgrade, downgrade, revision)
Calls:     core/config.py for DB_MIGRATION_URL, models/ so Alembic knows every table

Migrations run as the table OWNER (DB_MIGRATION_URL). The app itself runs as `pilot_app`
(DB_URL), which is not the owner, so row-level security always applies to it.
"""

from logging.config import fileConfig

from sqlalchemy import create_engine, pool

import app.models  # noqa: F401  (registers every table on Base.metadata)
from alembic import context
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import add_connect_retry

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(url=get_settings().db_migration_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().db_migration_url, poolclass=pool.NullPool)
    add_connect_retry(engine)  # Neon may need a moment to wake up
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
