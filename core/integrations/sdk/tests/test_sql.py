"""The SQL facade (ADR 0013 §1 and §3), on a SQLite file the test builds: no server, no
network. Identifiers hold quotes, spaces and dots, as real ones do."""

import sqlite3
from pathlib import Path

import pytest
from pydantic import SecretStr

from inceptiq_sdk import ConfigError, DatabaseError, QueryRefused, sql
from inceptiq_sdk.tables import ColumnType, RowQuery, table_version

pytestmark = pytest.mark.anyio
CUSTOMER = 'tab Cust"omer'
INVOICE = "tab Sales.Invoice"
SCHEMA = """
CREATE TABLE "tab Cust""omer" (name TEXT PRIMARY KEY, region TEXT, email TEXT);
CREATE TABLE "tab Sales.Invoice" (
  name TEXT PRIMARY KEY,
  customer TEXT REFERENCES "tab Cust""omer"(name),
  total NUMERIC(12, 2),
  paid BOOLEAN,
  posted DATE,
  "the.status" TEXT,
  blob BLOB
);
CREATE VIEW open_invoice AS SELECT name, total FROM "tab Sales.Invoice";
INSERT INTO "tab Cust""omer" VALUES ('C-1', 'west', 'a@x.example'), ('C-2', 'east', NULL);
INSERT INTO "tab Sales.Invoice" VALUES
  ('SI-3', 'C-2', 30.25, 0, '2026-03-01', 'paid', x'00'),
  ('SI-1', 'C-1', 10.10, 1, '2026-01-01', 'paid', NULL),
  ('SI-2', NULL, 20.00, 0, '2026-02-01', 'on_account', NULL);
"""
COUNT = 'SELECT count(*) FROM "tab Sales.Invoice"'
DELETE = 'DELETE FROM "tab Sales.Invoice"'
INV = f"main.{INVOICE}"
CUS = f"main.{CUSTOMER}"


def col(table: str, column: str) -> dict[str, str]:
    return {"table": table, "column": column}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def path(tmp_path: Path) -> Path:
    file = tmp_path / "erp.db"
    with sqlite3.connect(file) as conn:
        conn.executescript(SCHEMA)
    conn.close()
    return file


@pytest.fixture
def statements() -> list[str]:
    return []


@pytest.fixture
def db(path: Path, statements: list[str]) -> sql.Database:
    def creator() -> sqlite3.Connection:
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.set_trace_callback(statements.append)
        return conn

    return sql.open("sqlite://", creator=creator, setup=("PRAGMA query_only = ON",))


def query(**fields: object) -> RowQuery:
    return RowQuery.model_validate(
        {"table": INV, "columns": [col(INV, "name")], "limit": 10} | fields
    )


async def test_tables_lists_tables_and_views(db: sql.Database) -> None:
    found = await db.tables(["main"])
    assert {(t.ref, t.view) for t in found} == {
        (INV, False),
        (CUS, False),
        ("main.open_invoice", True),
    }
    assert {t.schema for t in await db.tables()} >= {"main"}


async def test_reflect_reads_types_keys_and_foreign_keys(db: sql.Database) -> None:
    table = await db.reflect(INV)
    assert (table.ref, table.view, table.primary_key) == (INV, False, ["name"])
    types = {c.name: c.type for c in table.columns}
    assert types == {
        "name": ColumnType.STR,
        "customer": ColumnType.STR,
        "total": ColumnType.DECIMAL,
        "paid": ColumnType.BOOL,
        "posted": ColumnType.DATE,
        "the.status": ColumnType.STR,
        "blob": ColumnType.OTHER,
    }
    customer = next(c for c in table.columns if c.name == "customer")
    assert customer.references is not None
    assert (customer.references.table, customer.references.column) == (CUS, "name")
    assert (await db.reflect("main.open_invoice")).view
    with pytest.raises(QueryRefused) as caught:
        await db.reflect("main.gone")
    assert caught.value.reason == "schema_changed"


async def test_a_read_joins_filters_orders_and_truncates(db: sql.Database) -> None:
    read = await db.select(
        query(
            columns=[
                col(INV, "name"),
                col(INV, "total"),
                col(INV, "posted"),
                col(INV, "paid"),
                col(CUS, "region"),
            ],
            joins=[{"column": col(INV, "customer"), "to": col(CUS, "name")}],
            where=[{"column": col(INV, "total"), "op": "ge", "value": "10.10"}],
            limit=2,
        )
    )
    assert read.rows == [
        ["SI-1", "10.10", "2026-01-01", True, "west"],
        ["SI-2", "20.00", "2026-02-01", False, None],  # outer join: kept
    ]
    assert read.truncated
    assert [c.type for c in read.columns][:2] == [ColumnType.STR, ColumnType.DECIMAL]
    assert read.version == table_version(await db.reflect(INV))


@pytest.mark.parametrize(
    ("where", "names"),
    [
        ({"op": "eq", "value": "paid"}, ["SI-1", "SI-3"]),
        ({"op": "ne", "value": "paid"}, ["SI-2"]),
        ({"op": "in", "value": ["on_account", "x"]}, ["SI-2"]),
        ({"op": "not_null"}, ["SI-1", "SI-2", "SI-3"]),
        ({"op": "is_null"}, []),
    ],
)
async def test_each_op_binds_its_value(
    db: sql.Database, statements: list[str], where: dict[str, object], names: list[str]
) -> None:
    filters = [{"column": col(INV, "the.status")} | where]
    read = await db.select(query(where=filters))
    assert [row[0] for row in read.rows] == names
    assert not read.truncated
    sent = next(s for s in statements if s.startswith("SELECT"))
    assert "on_account" not in sent
    assert "'paid'" not in sent  # always a bound parameter


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"columns": [col(INV, "gone")]}, "schema_changed"),
        ({"table": "main.gone"}, "schema_changed"),
        ({"columns": [col(INV, "blob")]}, "invalid_query"),
        ({"columns": [col(CUS, "region")]}, "invalid_query"),  # not joined
        (
            {"where": [{"column": col(INV, "total"), "op": "eq", "value": 1.5}]},
            "invalid_query",
        ),
        (
            {"where": [{"column": col(INV, "posted"), "op": "lt", "value": "soon"}]},
            "invalid_query",
        ),
        (
            {
                "joins": [
                    {"column": col(INV, "customer"), "to": col(CUS, "name")},
                    {"column": col(INV, "customer"), "to": col(CUS, "name")},
                ]
            },
            "invalid_query",
        ),
    ],
)
async def test_a_bad_query_is_refused_before_any_read(
    db: sql.Database,
    statements: list[str],
    change: dict[str, object],
    reason: str,
) -> None:
    try:
        bad = query(**change)
    except ValueError:  # a float is refused by the model itself
        return
    with pytest.raises(QueryRefused) as caught:
        await db.select(bad)
    assert caught.value.reason == reason
    assert not [s for s in statements if s.startswith("SELECT") and 'FROM "tab' in s]
    assert "gone" not in str(caught.value)


async def test_a_view_without_a_key_orders_by_its_columns(db: sql.Database) -> None:
    view = "main.open_invoice"
    read = await db.select(
        RowQuery.model_validate(
            {"table": view, "columns": [col(view, "name")], "limit": 5}
        )
    )
    assert [row[0] for row in read.rows] == ["SI-1", "SI-2", "SI-3"]


async def test_catalog_sql_binds_and_nothing_writes(db: sql.Database) -> None:
    count = COUNT + " WHERE total > :at_least"
    assert await db.scalar(count, {"at_least": 15}) == 2
    assert await db.rows("SELECT 1, 'a'") == [(1, "a")]
    with pytest.raises(DatabaseError) as caught:  # setup made the session read-only
        await db.scalar(DELETE)
    assert caught.value.code == "SQLITE_READONLY"
    assert "DELETE" not in str(caught.value)
    assert caught.value.__context__ is None
    assert await db.scalar(COUNT) == 3
    await db.aclose()


async def test_nothing_is_ever_committed(path: Path) -> None:
    db = sql.open(f"sqlite:///{path}")  # no read-only setup: we still never commit
    assert await db.scalar(DELETE + " RETURNING name") is not None
    assert await db.scalar(COUNT) == 3


async def test_a_driver_error_keeps_its_code_and_drops_its_words(
    tmp_path: Path,
) -> None:
    db = sql.open(f"sqlite:///{tmp_path / 'missing' / 'x.db'}")
    with pytest.raises(DatabaseError) as caught:
        await db.scalar("SELECT 1")
    assert caught.value.code == "SQLITE_CANTOPEN"
    assert "missing" not in str(caught.value)
    assert not caught.value.tls


def test_a_bad_url_never_shows_its_password() -> None:
    with pytest.raises(ConfigError) as caught:
        sql.open("nodriver+none://u@h/db", password=SecretStr("hunter2"))
    assert "hunter2" not in str(caught.value)
    assert caught.value.__context__ is None
    # Lazy: a URL with a password that needs escaping opens without connecting.
    opened = sql.open("postgresql+psycopg://u@h/db", password=SecretStr("p@ss/w:rd"))
    assert isinstance(opened, sql.Database)
