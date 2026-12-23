"""SQLite from an uploaded file (ADR 0013 §5): never a path. The bytes are loaded into
an in-memory database on every connection, query-only, untrusted schema, no
extensions, and a progress handler that stops a statement after 5 s."""

import hashlib
import sqlite3
import time
from collections.abc import Sequence
from typing import Final

from pydantic import SecretStr

from inceptiq_sdk import sql
from inceptiq_sdk.sql import Database
from iq_database.config import DatabaseConfig
from iq_database.engines.base import Checked, EngineBase

HEADER: Final = b"SQLite format 3\x00"
LIMIT_S = 5.0
WAL = 2
"""The header's read and write versions are 2 in WAL mode (bytes 18 and 19)."""


def _memory(content: bytes) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
    conn.deserialize(content)
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA trusted_schema = OFF")
    conn.execute("PRAGMA cell_size_check = ON")  # a crafted file can't corrupt reads
    conn.execute("PRAGMA mmap_size = 0")
    if hasattr(conn, "enable_load_extension"):
        conn.enable_load_extension(False)
    deadline = time.monotonic() + LIMIT_S
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    return conn


def file_problem(content: bytes) -> str | None:
    """Why the file can't be used, as a code (``not_sqlite``, ``wal``, ``damaged`` or
    ``no_tables``); ``None`` when it can."""
    if not content.startswith(HEADER) or len(content) < 100:
        return "not_sqlite"
    if WAL in (content[18], content[19]):
        return "wal"
    try:
        conn = _memory(content)
    except sqlite3.DatabaseError:
        return "damaged"
    try:
        check = conn.execute("PRAGMA quick_check").fetchone()
        tables = conn.execute(
            "SELECT count(*) FROM sqlite_schema WHERE type = 'table'"
            " AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
        ).fetchone()
    except sqlite3.DatabaseError:
        return "damaged"
    finally:
        conn.close()
    if check is None or check[0] != "ok":
        return "damaged"
    return None if tables and tables[0] else "no_tables"


def fingerprint(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()[:16]


class Sqlite(EngineBase):
    async def open(
        self, config: DatabaseConfig, password: SecretStr | None, content: bytes | None
    ) -> Database:
        del config, password
        data = content or b""
        return sql.open("sqlite://", creator=lambda: _memory(data))

    async def check(self, db: Database) -> Checked:
        version = str(await db.scalar("SELECT sqlite_version()"))
        return Checked(user="file", version=f"SQLite {version}")

    async def estimates(
        self, db: Database, schema: str, names: Sequence[str] | None = None
    ) -> dict[str, int | None]:
        """Counted, not estimated: ``names`` only when given (one table's sync)."""
        found: dict[str, int | None] = {}
        for table in await db.tables([schema]):
            if names is None or table.name in names:
                found[table.name] = None if table.view else await db.count(table.ref)
        return found

    def visible(self, schema: str, config: DatabaseConfig) -> bool:
        return schema == "main"

    def tenant(self, config: DatabaseConfig) -> str:
        return "an uploaded file"
