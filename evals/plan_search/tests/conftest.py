"""The core DB fixtures, for the golden check through Postgres (``-m integration``)."""

import os

import pytest

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://inceptiq:inceptiq@localhost:5432/inceptiq"
)
os.environ.setdefault("IQ_PUBLIC_URL", "http://localhost:3000")

from core.db.testing import db, db_url

__all__ = ["db", "db_url"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
