"""The database plugin's tests: core's scratch-schema fixtures, for the tests that run
the plugin through core's index and read (``test_index.py``)."""

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://inceptiq:inceptiq@localhost:5432/inceptiq"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")  # not the stack's db 0

from core.db.testing import db_url, engine_on

__all__ = ["db_url", "engine_on"]
