"""The mapping cases' demo database read (``evals/protolab/demo_db.py``), offline: the
set's ``database.config`` reaches the plugin as given, a read comes back as read, a
plugin failure is a ``ReadRefused`` with its fixed reason, and a database that isn't up
stops the run with what to do. The plugin's ``connect`` is stubbed."""

from dataclasses import dataclass
from typing import Any

import pytest

from core.integrations.table_read import ReadRefused
from evals.protolab import cases, demo_db
from inceptiq_sdk import QueryRefused
from inceptiq_sdk.tables import RowQuery, Rows

pytestmark = pytest.mark.anyio
QUERY = RowQuery.model_validate(
    {"table": "s.t", "columns": [{"table": "s.t", "column": "c"}], "limit": 1}
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass
class Health:
    ok: bool


class FakeConnection:
    def __init__(self, *, ok: bool = True, refuse: bool = False) -> None:
        self.ok, self.refuse, self.closed = ok, refuse, False

    async def health(self) -> Health:
        return Health(self.ok)

    async def read_rows(self, query: RowQuery) -> Any:
        if self.refuse:
            raise QueryRefused("schema_changed", "a column went")
        return query

    async def aclose(self) -> None:
        self.closed = True


def stub(
    monkeypatch: pytest.MonkeyPatch, connection: FakeConnection | None
) -> list[Any]:
    given: list[Any] = []

    async def connect(config: Any, credentials: Any) -> FakeConnection:
        given.append(config)
        del credentials
        if connection is None:
            raise OSError("refused")
        return connection

    monkeypatch.setattr(demo_db.plugin, "connect", connect)
    return given


async def test_the_sets_config_reaches_the_plugin_and_reads_come_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = FakeConnection()
    given = stub(monkeypatch, connection)
    config = cases.database(cases.DEV)["config"]
    async with demo_db.demo_reader(config) as read:
        got: Rows = await read(QUERY)
    assert got == QUERY  # the stub echoes the query: it was read as asked
    assert given == [config]
    assert connection.closed


async def test_a_plugin_failure_is_a_fixed_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub(monkeypatch, FakeConnection(refuse=True))
    async with demo_db.demo_reader({}) as read:
        with pytest.raises(ReadRefused) as refused:
            await read(QUERY)
    assert refused.value.reason == "schema_changed"


async def test_a_database_that_isnt_up_stops_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub(monkeypatch, None)
    with pytest.raises(RuntimeError, match="make dbs"):
        async with demo_db.demo_reader({}):
            pass
    sick = FakeConnection(ok=False)
    stub(monkeypatch, sick)
    with pytest.raises(RuntimeError, match="isn't healthy"):
        async with demo_db.demo_reader({}):
            pass
    assert sick.closed
