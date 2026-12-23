"""Reading a connected database for a simulation (ADR 0013 §8; seams 1 to 8 with ADR
0012): the tables the frame may map, the check every ``RowQuery`` passes, and the read.

- **``table_list``** gives the frame the in-scope tables of switched-on connections,
  without samples, and with no code list for a column marked personal now (the current
  marks win over the stored ones): at most 40, the 40 sharing the most words with the
  request's text when more are in scope. Names, comments and code lists are
  business-controlled text: the frame's prompt treats them as data.
- **``check_query``** is shared by the frame's check and the read, so they agree. Its
  problems name tables and columns, never a value.
- **``read_rows``** refuses before any network call when the connection is off or
  unhealthy or the query doesn't check, reads within 10 s, and logs ``plugin.read_rows``
  with counts only. Rows come back as read, capped. A failure is a ``ReadRefused`` with
  a fixed reason, never retried: the simulation falls back to generated records.

Rows never reach a model, and nothing here writes ``example`` rows.
"""

import asyncio
import time
import uuid
from collections.abc import Mapping, Sequence

from pydantic import JsonValue

from core.db import Session
from core.db.repos import connections
from core.db.repos import tables as repo
from core.db.rows import ConnectionRow
from core.integrations import sensitive, service
from core.integrations.registry import Registry
from core.integrations.table_sync import StoredTable
from core.logging import get_logger
from inceptiq_sdk import (
    AuthError,
    ConnectRefused,
    DatabaseError,
    PluginError,
    QueryRefused,
)
from inceptiq_sdk.tables import (
    Cell,
    Column,
    ColumnRef,
    ColumnType,
    RowQuery,
    Rows,
    bind,
)

FRAME_TABLES = 40
"""Tables the frame sees at most. Note: ranked by shared words, not by meaning."""
READ_TIMEOUT_S = 10.0
REASONS = frozenset(
    {
        "not_in_scope",
        "schema_changed",
        "invalid_query",
        "auth_refused",
        "timeout",
        "unreachable",
    }
)

log = get_logger("core.integrations.table_read")


class ReadRefused(Exception):  # noqa: N818 - ADR 0013 §8 names it
    """A read refused or failed, with a fixed ``reason``: never retried."""

    def __init__(self, reason: str, problems: Sequence[str] = ()) -> None:
        super().__init__(reason)
        self.reason = reason
        self.problems = list(problems)


def _words(texts: Sequence[str | None]) -> set[str]:
    return {w for text in texts if text for w in sensitive.parts(text) if len(w) > 2}


def _rank(tables: list[StoredTable], text: str, limit: int) -> list[StoredTable]:
    wanted = _words([text])

    def shared(table: StoredTable) -> int:
        named = [table.name, table.comment]
        named += [part for c in table.columns for part in (c.name, c.comment)]
        return len(wanted & _words(named))

    return sorted(tables, key=lambda t: (-shared(t), t.ref))[:limit]


async def table_list(
    session: Session, project_id: uuid.UUID, *, text: str, limit: int = FRAME_TABLES
) -> list[StoredTable]:
    """The frame's tables: every table in the scope of a switched-on connection, as
    last read, without its sample."""
    scoped = {
        (row.plugin_id, ref)
        for row in await connections.list_connections(session, project_id)
        if row.enabled
        for ref in service.in_scope(row)
    }
    rows = {
        row.plugin_id: row
        for row in await connections.list_connections(session, project_id)
        if row.enabled
    }
    nodes = await repo.table_nodes(session, project_id)
    tables = [
        _current(StoredTable.model_validate(n.attrs), rows[n.system])
        for n in nodes
        if (n.system, n.ref) in scoped
    ]
    return tables if len(tables) <= limit else _rank(tables, text, limit)


def _column(tables: Mapping[str, StoredTable], ref: ColumnRef) -> Column | None:
    table = tables.get(ref.table)
    return (
        next((c for c in table.columns if c.name == ref.column), None)
        if table
        else None
    )


def _joins(query: RowQuery, tables: Mapping[str, StoredTable]) -> list[str]:
    problems: list[str] = []
    joined = {query.table}
    for join in query.joins:
        source = _column(tables, join.column)
        where = f"{join.column.table}.{join.column.column}"
        if join.column.table not in joined:
            problems.append(f"{where}: its table isn't in the read yet")
        elif source is None or source.references != join.to:
            problems.append(f"{where}: no foreign key to {join.to.table}")
        elif tables[join.to.table].primary_key != [join.to.column]:
            problems.append(f"{where}: the join isn't many-to-one")
        joined.add(join.to.table)
    return problems


def _values(where: str, column: Column, values: list[Cell], op: str) -> list[str]:
    try:
        for value in values:
            bind(value, column.type)
    except ValueError:
        return [f"{where}: a value isn't of its type ({column.type})"]
    codes = column.values or []
    listed = op in ("eq", "in") and column.type is ColumnType.STR and bool(codes)
    if listed and any(value not in codes for value in values):
        return [f"{where}: a value isn't one of its codes"]
    return []


def check_query(query: RowQuery, tables: Mapping[str, StoredTable]) -> list[str]:
    """What's wrong with ``query`` against the in-scope ``tables`` (by ref): every
    table in scope, every column there and readable, every join along a foreign key
    to a key (many-to-one), every value of its column's type and, for ``eq`` and
    ``in`` on a column with a code list, one of its codes. Empty: it checks."""
    refs = [query.table, *(j.to.table for j in query.joins)]
    if missing := [f"{ref}: not in scope" for ref in refs if ref not in tables]:
        return missing
    problems = _joins(query, tables)
    joined = set(refs)
    for ref in [*query.columns, *(w.column for w in query.where)]:
        column, where = _column(tables, ref), f"{ref.table}.{ref.column}"
        if ref.table not in joined:
            problems.append(f"{where}: its table isn't in the read")
        elif column is None:
            problems.append(f"{where}: no such column")
        elif column.type is ColumnType.OTHER:
            problems.append(f"{where}: its type can't be read")
    for filt in query.where:
        column = _column(tables, filt.column)
        if column is not None and filt.op not in ("is_null", "not_null"):
            values = filt.value if isinstance(filt.value, list) else [filt.value]
            where = f"{filt.column.table}.{filt.column.column}"
            problems += _values(where, column, values, filt.op)
    return problems


def failure(exc: Exception) -> str:
    """A read's failure as its fixed reason."""
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, QueryRefused):
        return "schema_changed" if exc.reason == "schema_changed" else "invalid_query"
    auth = isinstance(exc, ConnectRefused) and exc.reason == "auth_refused"
    if (
        auth
        or isinstance(exc, AuthError)
        or (isinstance(exc, DatabaseError) and exc.auth)
    ):
        return "auth_refused"
    return "unreachable"


def _current(table: StoredTable, row: ConnectionRow) -> StoredTable:
    """``table`` for the frame, under the marks as they are now: a column an admin
    marked since the last read loses its code list at once, and no sample is sent."""
    now = {m.column: m.sensitive for m in row.scope.marks if m.table == table.ref}
    marked = {c.name for c in table.columns if now.get(c.name, c.name in table.marked)}
    columns = [
        c.model_copy(update={"values": None}) if c.name in marked else c
        for c in table.columns
    ]
    return table.model_copy(
        update={"columns": columns, "marked": sorted(marked), "sample": []}
    )


async def connection(
    session: Session, registry: Registry, project_id: uuid.UUID
) -> ConnectionRow:
    """The project's switched-on, healthy database connection.

    Raises:
        ReadRefused: ``not_in_scope`` (none), ``auth_refused`` or ``unreachable``.
    """
    for manifest in registry.manifests():
        if manifest.category != "database" or manifest.id not in registry.modes():
            continue
        row = await connections.find_connection(session, project_id, manifest.id)
        if row is not None and row.enabled:
            if row.health != "ok":
                code = row.details.health_code if row.details else None
                raise ReadRefused(code if code == "auth_refused" else "unreachable")
            return row
    raise ReadRefused("not_in_scope")


def _logged(
    row: ConnectionRow, query: RowQuery, started: float, **fields: object
) -> None:
    log.info(
        "plugin.read_rows",
        plugin_id=row.plugin_id,
        connection_id=str(row.id),
        duration_ms=round((time.perf_counter() - started) * 1000),
        **fields,
    )


async def read_rows(
    session: Session,
    registry: Registry,
    project_id: uuid.UUID,
    query: RowQuery,
) -> Rows:
    """Read ``query``'s rows from the project's database, as read and capped. Ends the
    caller's read transaction before the network call.

    Raises:
        ReadRefused: ``not_in_scope``, ``invalid_query`` (with its problems),
            ``schema_changed``, ``auth_refused``, ``timeout`` or ``unreachable``.
    """
    row = await connection(session, registry, project_id)
    nodes = await repo.table_nodes(
        session, project_id, system=row.plugin_id, refs=service.in_scope(row)
    )
    tables = {n.ref: StoredTable.model_validate(n.attrs) for n in nodes}
    if problems := check_query(query, tables):
        scoped = any(p.endswith(": not in scope") for p in problems)
        raise ReadRefused("not_in_scope" if scoped else "invalid_query", problems)
    await session.commit()  # no transaction across the network
    started = time.perf_counter()
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            opened = await service.open_connection(registry, row)
            read = await opened.read_rows(query)
    except (PluginError, TimeoutError) as exc:
        reason = failure(exc)
        _logged(row, query, started, outcome="error", error={"kind": reason})
        if reason == "schema_changed":
            patch: dict[str, JsonValue] = {"error_code": "schema_changed"}
            await connections.set_sync(session, project_id, row.id, query.table, patch)
            await session.commit()
        raise ReadRefused(reason) from None
    out = read
    counts = {
        "tables": 1 + len(query.joins),
        "columns": len(query.columns),
        "rows": len(out.rows),
        "truncated": out.truncated,
    }
    _logged(row, query, started, outcome="ok", attrs=counts)
    return out
