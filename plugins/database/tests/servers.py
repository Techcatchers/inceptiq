"""The test servers' worlds (ADR 0013 §12): a throwaway database ``iq_dbtest`` with
``iq_reader`` (reads) and ``iq_writer`` (may write), on two servers.

- **Postgres:** whichever ``DATABASE_URL`` names (compose's, ci-local's throwaway one,
  the pipeline's service). Every role, schema and table is made here, idempotently,
  and dropped afterwards, so a fresh server is enough.
- **MySQL** (``test-mysql``) and the demo's MariaDB (``demo-erpdb``), from ``make dbs``:
  CI has neither, so a test that needs one is skipped, with the reason in the summary,
  when its port doesn't answer within a second.

The tests call the plugin directly, so core's guard isn't in the way."""

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

import psycopg
import pymysql
import pytest
from psycopg import sql

from plugins.database.tests.world import CUSTOMERS, INVOICES, MYSQL, POSTGRES

DB = "iq_dbtest"
READER, WRITER = "iq_reader", "iq_writer"
PASSWORDS = {READER: "reader-local-1", WRITER: "writer-local-1"}
"""Local values for throwaway roles on local test servers."""
PG_ADMIN = "postgresql://inceptiq:inceptiq@localhost:5432/inceptiq"
MYSQL_PORT = 3307
DEMO_PORT = 3308
ROLES = (READER, WRITER, "iq_column", "iq_writers")
"""Every role a test makes: dropped once ``iq_dbtest`` is, so a server keeps none."""


def _pg_admin() -> str:
    url = os.environ.get("DATABASE_URL", PG_ADMIN)
    return url.replace("postgresql+psycopg://", "postgresql://")


def pg_server() -> tuple[str, str, int]:
    """The Postgres the tests use, as the plugin reaches it: ``DATABASE_URL``'s host,
    its address and its port."""
    parts = urlsplit(_pg_admin())
    host = parts.hostname or "localhost"
    return host, socket.gethostbyname(host), parts.port or 5432


def require(port: int, what: str) -> None:
    """Skip, saying why, when nothing answers on ``port``: CI runs no MySQL."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        pytest.skip(f"{what} isn't running on 127.0.0.1:{port}: `make dbs` starts it")


def _pg_roles(cur: psycopg.Cursor) -> None:
    for role, password in PASSWORDS.items():
        cur.execute(
            sql.SQL(
                "DO $$ BEGIN CREATE ROLE {} LOGIN; EXCEPTION WHEN duplicate_object"
                " THEN NULL; END $$"
            ).format(sql.Identifier(role))
        )
        cur.execute(
            sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)
            )
        )


def _pg_fill(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cur.execute(POSTGRES)
        cur.executemany(
            "INSERT INTO sales.customer VALUES (%s, %s, %s, '\\x00')", CUSTOMERS
        )
        cur.executemany(
            "INSERT INTO sales.invoice VALUES (%s, %s, %s, %s, %s)", INVOICES
        )
        cur.execute("ANALYZE")
        for role in PASSWORDS:
            cur.execute(
                sql.SQL("GRANT USAGE ON SCHEMA sales TO {}").format(
                    sql.Identifier(role)
                )
            )
            cur.execute(
                sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA sales TO {}").format(
                    sql.Identifier(role)
                )
            )
        cur.execute(
            "GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA sales TO iq_writer"
        )


@contextmanager
def postgres_world() -> Iterator[None]:
    """``iq_dbtest`` with the world in schema ``sales``; dropped afterwards."""
    admin = _pg_admin()
    with psycopg.connect(admin, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        cur.execute(f"CREATE DATABASE {DB}")
        _pg_roles(cur)
    _pg_fill(admin.rsplit("/", 1)[0] + f"/{DB}")
    try:
        yield
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
            for role in ROLES:  # their grants went with the database
                conn.execute(
                    sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role))
                )


def _mysql(database: str | None = None) -> pymysql.Connection:
    return pymysql.connect(
        host="127.0.0.1",
        port=MYSQL_PORT,
        user="root",
        password="inceptiq",
        database=database,
        autocommit=True,
    )


@contextmanager
def mysql_world() -> Iterator[None]:
    """``iq_dbtest`` on ``test-mysql``; dropped afterwards. Skips without it."""
    require(MYSQL_PORT, "test-mysql")
    with _mysql() as conn, conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS {DB}")
        cur.execute(f"CREATE DATABASE {DB}")
        for role, password in PASSWORDS.items():
            cur.execute(f"DROP USER IF EXISTS '{role}'@'%'")
            cur.execute(f"CREATE USER '{role}'@'%%' IDENTIFIED BY %s", (password,))
            cur.execute(f"GRANT SELECT, SHOW VIEW ON {DB}.* TO '{role}'@'%'")
        cur.execute(f"GRANT INSERT, UPDATE, DELETE ON {DB}.* TO '{WRITER}'@'%'")
    with _mysql(DB) as conn, conn.cursor() as cur:
        for statement in MYSQL:
            cur.execute(statement)
        cur.executemany("INSERT INTO customer VALUES (%s, %s, %s, x'00')", CUSTOMERS)
        cur.executemany("INSERT INTO invoice VALUES (%s, %s, %s, %s, %s)", INVOICES)
        cur.execute("ANALYZE TABLE customer, invoice")
    try:
        yield
    finally:
        with _mysql() as conn, conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {DB}")


def pg_admin(*statements: str) -> None:
    """Run ``statements`` in ``iq_dbtest`` as the server's admin."""
    url = _pg_admin().rsplit("/", 1)[0] + f"/{DB}"
    with psycopg.connect(url, autocommit=True) as conn:
        for statement in statements:
            conn.execute(sql.SQL(statement))  # type: ignore[arg-type]


def mysql_admin(*statements: str) -> None:
    """Run ``statements`` on ``test-mysql`` as root."""
    with _mysql(DB) as conn, conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)
