"""Postgres through psycopg (ADR 0013 §3, §4): the pinned address as ``hostaddr`` and
the typed name as ``host``, so TLS verifies the name; every session read-only with time
limits, set by ``options`` before the first statement."""

import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

from pydantic import SecretStr

from inceptiq_sdk import sql
from inceptiq_sdk.sql import Database
from iq_database.config import DatabaseConfig, Tls
from iq_database.engines.base import Checked, EngineBase

OPTIONS = (
    "-c default_transaction_read_only=on -c statement_timeout=5000"
    " -c lock_timeout=1000 -c idle_in_transaction_session_timeout=10000"
)
ROLE = """
SELECT bool_or(rolsuper), bool_or(rolcreaterole), bool_or(rolcreatedb),
       bool_or(rolreplication), bool_or(rolbypassrls)
FROM pg_roles WHERE pg_has_role(current_user, oid, 'MEMBER')
"""
"""The user's attributes and those of every role it can ``SET ROLE`` to."""
MEMBER = """
SELECT rolname FROM pg_roles
WHERE rolname IN ('pg_write_server_files', 'pg_execute_server_program',
                  'pg_write_all_data')
  AND pg_has_role(current_user, oid, 'MEMBER')
ORDER BY rolname
"""
TABLES = """
SELECT DISTINCT p.kind FROM pg_roles r
CROSS JOIN pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN unnest(ARRAY['INSERT', 'UPDATE', 'DELETE', 'TRUNCATE']) AS p(kind)
WHERE pg_has_role(current_user, r.oid, 'MEMBER')
  AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
  AND n.nspname <> 'information_schema' AND n.nspname NOT LIKE 'pg\\_%'
  AND CASE WHEN p.kind IN ('INSERT', 'UPDATE')
      THEN has_any_column_privilege(r.oid, c.oid, p.kind)
      ELSE has_table_privilege(r.oid, c.oid, p.kind) END
ORDER BY p.kind
"""
"""Write grants on any visible table: the user's and any role's it is a member of
(``SET ROLE`` reaches a ``NOINHERIT`` one), a column-level ``INSERT`` or ``UPDATE``
included."""
CREATE = """
SELECT count(*) FROM pg_namespace
WHERE nspname <> 'information_schema' AND nspname NOT LIKE 'pg\\_%'
  AND has_schema_privilege(oid, 'CREATE')
"""
ESTIMATES = """
SELECT c.relname, c.reltuples::bigint, c.relkind FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = :schema AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
"""
FLAGS = ("SUPERUSER", "CREATEROLE", "CREATEDB", "REPLICATION", "BYPASSRLS")


class Postgres(EngineBase):
    auth_codes = frozenset({"28P01", "28000"})

    def __init__(self) -> None:
        self._ca: Path | None = None

    def _tls(self, config: DatabaseConfig) -> dict[str, object]:
        if config.tls is Tls.OFF:
            return {"sslmode": "disable"}
        if config.tls is Tls.REQUIRE:
            return {"sslmode": "require"}
        root = "system"
        if config.ca_pem:
            handle, name = tempfile.mkstemp(suffix=".pem")
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(config.ca_pem)
            self._ca = Path(name)
            root = name
        return {"sslmode": "verify-full", "sslrootcert": root}

    async def open(
        self, config: DatabaseConfig, password: SecretStr | None, content: bytes | None
    ) -> Database:
        del content
        url = f"postgresql+psycopg://{quote(config.user or '', safe='')}@/"
        args: dict[str, object] = {
            # Never a client file: no ~/.pgpass, no client certificate or key.
            "passfile": os.devnull,
            "sslcert": os.devnull,
            "sslkey": os.devnull,
            "host": config.host,
            "hostaddr": config.address,
            "port": config.port,
            "dbname": config.database,
            "connect_timeout": 5,
            "options": OPTIONS,
            "application_name": "inceptiq",
        } | self._tls(config)
        return sql.open(url, password=password, connect_args=args)

    async def check(self, db: Database) -> Checked:
        flags = (await db.rows(ROLE))[0]
        refused = [name for name, on in zip(FLAGS, flags, strict=True) if on]
        refused += [str(row[0]) for row in await db.rows(MEMBER)]
        refused += [str(row[0]) for row in await db.rows(TABLES)]
        creates = int(str(await db.scalar(CREATE) or 0))
        version = str(await db.scalar("SHOW server_version")).split(" ")[0]
        return Checked(
            user=str(await db.scalar("SELECT current_user")),
            version=f"Postgres {version}",
            refused=tuple(refused),
            warnings=["create_on_schema"] if creates else [],
        )

    async def estimates(
        self, db: Database, schema: str, names: Sequence[str] | None = None
    ) -> dict[str, int | None]:
        del names  # the catalog's estimates come in one read
        found: dict[str, int | None] = {}
        for name, tuples, kind in await db.rows(ESTIMATES, {"schema": schema}):
            count = int(str(tuples))
            found[str(name)] = None if kind == "v" or count < 0 else count
        return found

    def visible(self, schema: str, config: DatabaseConfig) -> bool:
        return schema != "information_schema" and not schema.startswith("pg_")

    async def close(self) -> None:
        if self._ca is not None:
            self._ca.unlink(missing_ok=True)
            self._ca = None
