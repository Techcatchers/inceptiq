"""Alembic's entry point. It runs sync, on the app's ``DATABASE_URL``, or on the
connection a caller (the integration tests) passes in ``config.attributes``."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from core.db import cr_models, sim_models  # noqa: F401  # pyright: ignore[reportUnusedImport] - registers the CR and simulation tables
from core.db.models import Base

config = context.config
if config.config_file_name and not config.attributes.get("connection"):
    fileConfig(config.config_file_name)


def _url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        msg = "DATABASE_URL isn't set"
        raise RuntimeError(msg)
    return url


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url=_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif (given := config.attributes.get("connection")) is not None:
    _run(given)
else:
    with create_engine(_url(), poolclass=pool.NullPool).connect() as connection:
        _run(connection)
