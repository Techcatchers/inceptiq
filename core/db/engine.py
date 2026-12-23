"""The database engine and sessions (ADR 0002 §1, PRD 13 §4).

One async engine per process, created in the app's lifespan. ``postgresql+psycopg://``
works sync and async, so Alembic runs sync with the same ``DATABASE_URL``.
"""

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

Session = AsyncSession
"""The session type, re-exported so callers above ``core.db`` never import SQLAlchemy."""

# Module state, not globals: one engine per process, set by init_engine().
_state: dict[str, async_sessionmaker[AsyncSession]] = {}
_engines: list[AsyncEngine] = []


def init_engine(url: str, *, echo: bool = False) -> None:
    """Create the process's engine. No connection opens until the first query.

    Raises:
        ValueError: ``url`` isn't a ``postgresql+psycopg://`` URL.
    """
    if not url.startswith("postgresql+psycopg://"):
        msg = "DATABASE_URL must start with postgresql+psycopg://"
        raise ValueError(msg)
    # hide_parameters: a failed statement's error would otherwise quote bound values,
    # tokens included. Echo still logs them: never turn it on with real tokens stored.
    engine = create_async_engine(
        url, echo=echo, pool_pre_ping=True, hide_parameters=True
    )
    _engines.append(engine)
    _state["sessions"] = async_sessionmaker(engine, expire_on_commit=False)


async def dispose_engine() -> None:
    """Close every pooled connection. Called when the lifespan ends."""
    _state.clear()
    while _engines:
        await _engines.pop().dispose()


def _sessions() -> async_sessionmaker[AsyncSession]:
    try:
        return _state["sessions"]
    except KeyError:
        msg = "init_engine() hasn't run: the app's lifespan creates the engine"
        raise RuntimeError(msg) from None


def new_session() -> AsyncSession:
    """A session for work that commits when it chooses, outside a request: a token
    refresh's own short transaction. Use it as ``async with new_session() as s``;
    anything uncommitted is rolled back when it closes."""
    return _sessions()()


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request (FastAPI's ``DbSession``). Callers commit; anything
    uncommitted is rolled back when the request ends."""
    async with _sessions()() as session:
        yield session


@asynccontextmanager
async def session_scope() -> AsyncGenerator[AsyncSession]:
    """A session for workers and scripts: committed on success, rolled back on error."""
    async with _sessions()() as session, session.begin():
        yield session
