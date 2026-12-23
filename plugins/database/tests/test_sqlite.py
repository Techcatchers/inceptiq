"""The plugin end to end on an uploaded SQLite file (ADR 0013 §5), offline: verify,
health, resources, the table node and reads. Also the file's refusals."""

import sqlite3
from collections.abc import Mapping
from typing import cast

import pytest
from iq_database import plugin
from iq_database.config import DatabaseConfig
from iq_database.connection import DatabaseConnection
from iq_database.engines.sqlite import LIMIT_S, file_problem
from pydantic import JsonValue

from inceptiq_sdk import ConfigError, ConnectRefused, QueryRefused, Scope
from inceptiq_sdk.tables import RowQuery, TableAttrs
from plugins.database.tests.world import sqlite_bytes

pytestmark = pytest.mark.anyio
CONFIG: dict[str, JsonValue] = {"engine": "sqlite"}
INV = "main.invoice"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def source(content: bytes):  # the UploadSource type is long
    async def read() -> bytes:
        return content

    return read


def col(table: str, column: str) -> dict[str, str]:
    return {"table": table, "column": column}


def query(**fields: object) -> RowQuery:
    raw: Mapping[str, object] = {
        "table": INV,
        "columns": [col(INV, "name")],
        "limit": 5,
    }
    return RowQuery.model_validate(dict(raw) | fields)


async def test_verify_names_the_file_and_never_a_path() -> None:
    config = DatabaseConfig.model_validate(CONFIG)
    found = await plugin.verify_credentials(config, None, upload=source(sqlite_bytes()))
    assert found.account == "file"
    assert found.external_id.startswith("sqlite:")
    assert found.server_version is not None
    assert found.server_version.startswith("SQLite 3.")
    assert found.tokens is None


def _wal(content: bytes) -> bytes:
    return content[:18] + b"\x02\x02" + content[20:]


def _empty() -> bytes:
    conn = sqlite3.connect(":memory:")
    content = conn.serialize()
    conn.close()
    return content or b"SQLite format 3\x00" + b"\x00" * 84


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"PK\x03\x04 a zip, not a database", "not_sqlite"),
        (_wal(sqlite_bytes()), "wal"),
        (sqlite_bytes()[:100] + b"\xff" * 4000, "damaged"),
        (_empty(), "no_tables"),
    ],
)
async def test_a_bad_file_is_refused_with_its_code(content: bytes, code: str) -> None:
    assert file_problem(content) == code
    config = DatabaseConfig.model_validate(CONFIG)
    with pytest.raises(ConnectRefused) as caught:
        await plugin.verify_credentials(config, None, upload=source(content))
    assert (caught.value.reason, caught.value.code) == ("bad_file", code)


async def test_no_file_is_an_invalid_field() -> None:
    config = DatabaseConfig.model_validate(CONFIG)
    with pytest.raises(ConfigError) as caught:
        await plugin.verify_credentials(config, None)
    assert caught.value.fields == ("file",)


async def test_a_connection_lists_reads_and_maps_the_tables() -> None:
    connection = await plugin.connect(CONFIG, {}, upload=source(sqlite_bytes()))
    try:
        assert (await connection.health()).ok
        listed = {r.ref: r.attrs for r in await connection.resources()}
        assert listed["main.invoice"] == {
            "schema": "main",
            "view": False,
            "rows_estimate": 60,
        }
        assert listed["main.open invoice"]["view"] is True
        batch = await connection.export_config(Scope(resources=[INV, "main.customer"]))
    finally:
        await connection.aclose()
    invoice, customer = (TableAttrs.model_validate(n.attrs) for n in batch.nodes)
    columns = {c.name: c for c in invoice.columns}
    assert columns["status"].values == ["on_account", "paid", "unpaid"]
    assert columns["name"].values is None  # 60 distinct: not a code list
    assert columns["customer"].references is not None
    assert len(invoice.sample) == 5
    assert invoice.sample[0]["grand total"] == "10.37"
    assert "photo" not in customer.sample[0]  # binary: never read
    assert {n.provenance.source_system for n in batch.nodes} == {"database"}


async def test_reads_join_filter_cap_and_stay_read_only() -> None:
    connection = await plugin.connect(CONFIG, {}, upload=source(sqlite_bytes()))
    try:
        read = await connection.read_rows(
            query(
                columns=[col(INV, "name"), col("main.customer", "customer_name")],
                joins=[
                    {"column": col(INV, "customer"), "to": col("main.customer", "name")}
                ],
                where=[
                    {"column": col(INV, "status"), "op": "eq", "value": "on_account"}
                ],
                limit=3,
            )
        )
        assert read.rows[0] == ["SI-0002", "Client 3"]
        assert read.truncated
        assert read.provenance.source_ref == INV
        with pytest.raises(QueryRefused) as caught:
            await connection.read_rows(query(columns=[col(INV, "gone")]))
        assert caught.value.reason == "schema_changed"
        db = await cast("DatabaseConnection", connection)._database()
        with pytest.raises(Exception, match="database error"):
            await db.scalar("DELETE FROM invoice RETURNING name")
    finally:
        await connection.aclose()


async def test_a_long_statement_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("iq_database.engines.sqlite.LIMIT_S", -1.0)
    assert LIMIT_S > 0
    connection = await plugin.connect(CONFIG, {}, upload=source(sqlite_bytes()))
    try:
        db = await cast("DatabaseConnection", connection)._database()
        slow = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT count(*) FROM n"
        with pytest.raises(Exception, match="database error"):
            await db.scalar(slow)
    finally:
        await connection.aclose()


async def test_the_file_opens_defensive_and_counts_only_its_table() -> None:
    from iq_database.engines.sqlite import Sqlite  # noqa: PLC0415

    connection = await plugin.connect(CONFIG, {}, upload=source(sqlite_bytes()))
    try:
        db = await cast("DatabaseConnection", connection)._database()
        assert await db.scalar("PRAGMA cell_size_check") == 1
        assert await db.scalar("PRAGMA mmap_size") in (0, None)  # none in memory
        assert await db.scalar("PRAGMA query_only") == 1
        counted = await Sqlite().estimates(db, "main", ["invoice"])
        assert counted == {"invoice": 60}
    finally:
        await connection.aclose()
