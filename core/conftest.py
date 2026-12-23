"""Fixtures for every test under core/.

Settings needs DATABASE_URL, REDIS_URL and IQ_PUBLIC_URL. Unit tests never open a
connection, so the compose stack's values do; CI's integration job sets its own.
"""

import os
from pathlib import Path

import pytest

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://inceptiq:inceptiq@localhost:5432/inceptiq"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")  # not the stack's db 0
os.environ.setdefault("IQ_PUBLIC_URL", "http://localhost:3000")

from core import index_store, llm, queue
from core.db.testing import committed, db, db_url, engine_on
from core.tests.index_cache import use_cache

for _name, _value in llm.stand_in_env().items():  # the boots build every alias's router
    os.environ.setdefault(_name, _value)  # a stand-in that calls nothing

__all__ = ["committed", "db", "db_url", "engine_on"]


@pytest.fixture(autouse=True)
def _no_redis(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests run without Redis, as they run without Postgres: the lifespan's queue
    connect is a no-op, and anything that enqueues fails loudly. Integration tests
    (``-m integration``) get the real queue."""
    if request.node.get_closest_marker("integration") is None:

        async def unconnected(url: str) -> None:
            del url

        monkeypatch.setattr(queue, "connect", unconnected)


@pytest.fixture(autouse=True)
def _index_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR 0018 task 6: every test's code index is a cache of its own on a bucket that
    holds nothing (``core.tests.index_cache``), so what a test seeds is a hit and
    anything else is ``IndexMissing``. No emulator; a storage test configures its own."""
    monkeypatch.setattr(index_store, "_state", {})
    use_cache(tmp_path)


@pytest.fixture(autouse=True)
def _provisional_titles(monkeypatch: pytest.MonkeyPatch) -> None:
    """The understand job runs LOGIQ's Titler before the Clarifier, on a model call
    the Clarifier's scripted tests don't script: here it does nothing. The Titler's own
    tests put ``titling.retitle`` back."""
    from core.cr import understand  # noqa: PLC0415 - only once a test runs

    async def untitled(cr_id: str, trace_id: str) -> None:
        del cr_id, trace_id

    monkeypatch.setattr(understand, "_retitle", untitled)
