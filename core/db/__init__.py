"""The database facade (ADR 0002 §1, PRD 13 §4): the only package that imports
SQLAlchemy, psycopg or Alembic. Repositories live in ``core.db.repos`` and return the
pydantic models in ``core.db.rows``."""

from core.db.engine import (
    Session,
    dispose_engine,
    get_session,
    init_engine,
    new_session,
    session_scope,
)
from core.db.rows import ConflictError, LockTimeoutError, StorageError

__all__ = [
    "ConflictError",
    "LockTimeoutError",
    "Session",
    "StorageError",
    "dispose_engine",
    "get_session",
    "init_engine",
    "new_session",
    "session_scope",
]
