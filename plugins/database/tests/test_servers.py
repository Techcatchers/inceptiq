"""The plugin on real servers (ADR 0013 §3, §12): the Postgres ``DATABASE_URL`` names
and ``test-mysql`` (``make dbs``), each with a throwaway ``iq_dbtest``, and the demo's
MariaDB; the MySQL ones skip, saying so, when not running. A user that can write is
refused; every session is read-only even for one."""

from collections.abc import Iterator
from typing import cast

import pytest
from iq_database import plugin
from iq_database.config import DatabaseConfig, DatabaseCredentials
from iq_database.connection import DatabaseConnection
from pydantic import JsonValue, SecretStr

from inceptiq_sdk import ConnectRefused, DatabaseError, Scope
from inceptiq_sdk.tables import RowQuery, TableAttrs
from plugins.database.tests.servers import (
    DB,
    DEMO_PORT,
    MYSQL_PORT,
    PASSWORDS,
    READER,
    WRITER,
    mysql_world,
    pg_admin,
    pg_server,
    postgres_world,
    require,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
LOCAL = {"host": "localhost", "address": "127.0.0.1", "tls": "off", "database": DB}
PG_HOST, PG_ADDRESS, PG_PORT = pg_server()
SERVERS: dict[str, dict[str, JsonValue]] = {
    "postgres": LOCAL
    | {"engine": "postgres", "host": PG_HOST, "address": PG_ADDRESS, "port": PG_PORT},
    "mysql": LOCAL | {"engine": "mysql", "port": MYSQL_PORT},
}
SCHEMA = {"postgres": "sales", "mysql": DB}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(params=["postgres", "mysql"])
def engine(request: pytest.FixtureRequest) -> Iterator[str]:
    name = str(request.param)
    with postgres_world() if name == "postgres" else mysql_world():
        yield name


def settings(engine: str, user: str = READER) -> dict[str, JsonValue]:
    return SERVERS[engine] | {"user": user}


def secrets(user: str = READER) -> dict[str, SecretStr]:
    return {"password": SecretStr(PASSWORDS[user])}


async def verify(engine: str, user: str = READER, password: str | None = None):
    config = DatabaseConfig.model_validate(settings(engine, user))
    credentials = DatabaseCredentials.model_validate(
        {"password": SecretStr(password or PASSWORDS[user])}
    )
    return await plugin.verify_credentials(config, credentials)


async def test_a_reader_connects_and_a_writer_is_refused(engine: str) -> None:
    found = await verify(engine)
    assert found.account == READER
    assert found.server_version is not None
    assert found.warnings == []
    with pytest.raises(ConnectRefused) as caught:
        await verify(engine, WRITER)
    assert caught.value.reason == "role_can_write"
    assert {"INSERT", "UPDATE", "DELETE"} <= set(caught.value.privileges)


async def test_a_wrong_password_and_a_closed_port_have_their_reasons(
    engine: str,
) -> None:
    with pytest.raises(ConnectRefused) as caught:
        await verify(engine, password="wrong")
    assert caught.value.reason == "auth_refused"
    config = DatabaseConfig.model_validate(settings(engine) | {"port": 1})
    with pytest.raises(ConnectRefused) as caught:
        await plugin.verify_credentials(
            config, DatabaseCredentials(password=SecretStr(PASSWORDS[READER]))
        )
    assert caught.value.reason == "unreachable"


async def test_the_index_and_a_read_through_the_live_catalog(engine: str) -> None:
    schema = SCHEMA[engine]
    invoice, customer = f"{schema}.invoice", f"{schema}.customer"
    connection = await plugin.connect(settings(engine), secrets())
    try:
        assert (await connection.health()).ok
        refs = {r.ref for r in await connection.resources()}
        assert refs == {invoice, customer, f"{schema}.open invoice"}
        (node,) = (await connection.export_config(Scope(resources=[invoice]))).nodes
        read = await connection.read_rows(
            RowQuery.model_validate(
                {
                    "table": invoice,
                    "columns": [
                        {"table": invoice, "column": "grand total"},
                        {"table": customer, "column": "customer_name"},
                    ],
                    "joins": [
                        {
                            "column": {"table": invoice, "column": "customer"},
                            "to": {"table": customer, "column": "name"},
                        }
                    ],
                    "where": [
                        {
                            "column": {"table": invoice, "column": "posted"},
                            "op": "ge",
                            "value": "2027-01-28",
                        }
                    ],
                    "limit": 1,
                }
            )
        )
    finally:
        await connection.aclose()
    attrs = TableAttrs.model_validate(node.attrs)
    status = next(c for c in attrs.columns if c.name == "status")
    assert status.values == ["on_account", "paid", "unpaid"]
    assert attrs.rows_estimate == 60
    assert read.rows == [["19.99", "Client 4"]]
    assert read.truncated


async def test_even_a_writers_session_is_read_only(engine: str) -> None:
    connection = await plugin.connect(settings(engine, WRITER), secrets(WRITER))
    table = "sales.invoice" if engine == "postgres" else "invoice"
    try:
        db = await cast("DatabaseConnection", connection)._database()
        with pytest.raises(DatabaseError):
            await db.rows(f"DELETE FROM {table}")  # noqa: S608 - a fixed name
        assert await db.scalar(f"SELECT count(*) FROM {table}") == 60  # noqa: S608
    finally:
        await connection.aclose()


async def test_mysql_never_sends_a_local_file() -> None:
    with mysql_world():
        connection = await plugin.connect(settings("mysql"), secrets())
        try:
            db = await cast("DatabaseConnection", connection)._database()
            with pytest.raises(DatabaseError):
                await db.rows("LOAD DATA LOCAL INFILE '/etc/hosts' INTO TABLE invoice")
        finally:
            await connection.aclose()


async def test_the_demo_database_reads_as_mariadb() -> None:
    require(DEMO_PORT, "demo-erpdb")
    demo = LOCAL | {
        "engine": "mysql",
        "port": DEMO_PORT,
        "database": "erp_demo",
        "user": "iq_reader",
    }
    connection = await plugin.connect(demo, {"password": SecretStr("iq-reader-local")})
    try:
        assert (await connection.health()).ok
        refs = {r.ref for r in await connection.resources()}
    finally:
        await connection.aclose()
    assert "erp_demo.tabSales Invoice" in refs


async def test_postgres_refuses_a_column_grant_and_a_writing_role() -> None:
    with postgres_world():
        pg_admin(
            "DROP ROLE IF EXISTS iq_column",
            "CREATE ROLE iq_column LOGIN PASSWORD 'column-local-1'",
            "GRANT USAGE ON SCHEMA sales TO iq_column",
            "GRANT SELECT ON ALL TABLES IN SCHEMA sales TO iq_column",
            "GRANT INSERT (status) ON sales.invoice TO iq_column",
        )
        config = DatabaseConfig.model_validate(settings("postgres", "iq_column"))
        credentials = DatabaseCredentials(password=SecretStr("column-local-1"))
        with pytest.raises(ConnectRefused) as caught:
            await plugin.verify_credentials(config, credentials)
        assert caught.value.privileges == ("INSERT",)
        pg_admin(
            "REVOKE INSERT (status) ON sales.invoice FROM iq_column",
            "DROP ROLE IF EXISTS iq_writers",
            "CREATE ROLE iq_writers NOLOGIN",
            "GRANT UPDATE ON sales.invoice TO iq_writers",
            "ALTER ROLE iq_column NOINHERIT",
            "GRANT iq_writers TO iq_column",
        )
        with pytest.raises(ConnectRefused) as caught:  # SET ROLE reaches it
            await plugin.verify_credentials(config, credentials)
        assert caught.value.privileges == ("UPDATE",)
        # postgres_world drops iq_column and iq_writers with the database.


async def test_a_grant_added_later_fails_the_health_check() -> None:
    with postgres_world():
        connection = await plugin.connect(settings("postgres"), secrets())
        try:
            assert (await connection.health()).ok
            pg_admin("GRANT DELETE ON sales.customer TO iq_reader")
            with pytest.raises(ConnectRefused) as caught:
                await connection.health()
            assert (caught.value.reason, caught.value.privileges) == (
                "role_can_write",
                ("DELETE",),
            )
        finally:
            await connection.aclose()
