import pytest

import core.api.auth.router as router_module
from core.db.rows import Person


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests run without Postgres: the status route's person upsert answers "no
    org yet". core/api/tests/test_profile.py covers the real one (-m integration)."""

    async def no_org(*_args: object, **_kwargs: object) -> Person | None:
        return None

    monkeypatch.setattr(router_module, "ensure_person", no_org)
