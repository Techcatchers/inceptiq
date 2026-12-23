"""One database table's sync (ADR 0013 §6, §7), run by ``sync.sync_resource`` on the
``tickets`` queue (short jobs): on scope save, Sync now and reconnect; no cron, since
rows are read fresh at simulation.

``export_config`` for that one table → the node checked → the personal-data marks
(the admin's over the suggestion) → a marked column's code list dropped → the one node
stored, its sample as read (admins only see it), in a transaction that holds the
connection's row lock and re-checks the scope. Nothing here logs a name or a value.

The status is ``{status, columns, rows_estimate, synced_at, error_code}``; a failure's
``error_code`` is ``not_found``, ``auth_refused``, ``timeout`` or ``unreachable``,
each with a fixed text the UI doesn't show.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import JsonValue

from core.db import session_scope
from core.db.repos import connections
from core.db.repos import tables as repo
from core.db.rows import ConnectionRow, Mark
from core.integrations import plan_sync, sensitive, service
from core.integrations.netguard import AddressRefused
from core.integrations.registry import Registry
from inceptiq_sdk import (
    AuthError,
    Batch,
    ConnectRefused,
    DatabaseError,
    PluginContractError,
    QueryRefused,
    Scope,
)
from inceptiq_sdk.tables import TableAttrs, check, table_version

REASONS = {
    "not_found": "the table is no longer in the database, or the user can't see it",
    "auth_refused": "the database refused the stored user or password",
    "timeout": "the read took too long and was stopped",
    "unreachable": "the database didn't answer",
    "out_of_scope": "the table isn't in the project's scope",
}
"""Every ``error_code`` a failed table's status may carry, with its fixed text."""


class StoredTable(TableAttrs):
    """A ``table`` node's attrs as core stores them: the plugin's, with each
    column's final mark and the heuristic's suggestion (so the UI can say "Changed by
    you")."""

    marked: list[str]
    suggested: list[str]


def error_code(exc: Exception) -> str:
    """A failed table's ``error_code``: never the plugin's words."""
    if isinstance(exc, plan_sync.OutOfScopeError):
        return "out_of_scope"
    if isinstance(exc, QueryRefused):
        return "not_found"
    refused = isinstance(exc, ConnectRefused) and exc.reason == "auth_refused"
    if (
        refused
        or isinstance(exc, AuthError)
        or (isinstance(exc, DatabaseError) and exc.auth)
    ):
        return "auth_refused"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, AddressRefused):
        return "unreachable"
    return "unreachable"


def checked(batch: Batch, ref: str) -> TableAttrs:
    """The batch's one node, the table asked for, with valid attrs.

    Raises:
        PluginContractError: Not exactly that one ``table`` node, or bad attrs.
    """
    if len(batch.nodes) != 1 or batch.edges or batch.facts:
        msg = "a table's export holds its one node and nothing else"
        raise PluginContractError(msg)
    (node,) = batch.nodes
    attrs = check(node)
    if node.ref != ref or attrs is None:
        msg = "the export isn't the table asked for"
        raise PluginContractError(msg)
    return attrs


def apply_marks(ref: str, attrs: TableAttrs, overrides: Sequence[Mark]) -> StoredTable:
    """``attrs`` with each column's final mark (``overrides``: the admin's, over the
    suggestion): a marked column keeps no code list. The sample is kept as read."""
    marks = {(m.table, m.column): m.sensitive for m in overrides}
    keys = attrs.primary_key
    final = sensitive.sensitive(ref, attrs.columns, marks, keys)
    hidden = {name for name, on in final.items() if on}
    columns = [
        c.model_copy(update={"values": None}) if c.name in hidden else c
        for c in attrs.columns
    ]
    return StoredTable.model_validate(
        attrs.model_dump(by_alias=True)
        | {
            "columns": [c.model_dump() for c in columns],
            "marked": sorted(hidden),
            "suggested": sorted(
                c.name
                for c in attrs.columns
                if sensitive.suggested(ref, c, marks, keys)
            ),
        }
    )


async def sync_table(
    registry: Registry, row: ConnectionRow, ref: str
) -> dict[str, JsonValue]:
    """Sync one table of ``row`` (loaded through its project). Returns the status: ``ok`` with its counts, or
    ``skipped`` when the table left the scope (or the connection went, or was
    switched off) before the store.

    Raises:
        plan_sync.OutOfScopeError: ``ref`` isn't in the saved scope; the plugin isn't
            called.
        PluginError: The plugin failed or broke its contract; nothing is stored.
    """
    plan_sync.require_in_scope(row, [ref])
    connection = await service.open_connection(registry, row)
    attrs = checked(await connection.export_config(Scope(resources=[ref])), ref)
    now = datetime.now(UTC)
    async with session_scope() as session:
        current = await connections.lock_connection(session, row.project_id, row.id)
        if (
            current is None
            or not current.enabled
            or ref not in service.in_scope(current)
        ):
            return {"status": "skipped"}
        # The marks as they are now, under the lock: a mark saved mid-read applies.
        stored = apply_marks(ref, attrs, current.scope.marks)
        node = repo.TableNode(
            system=row.plugin_id,
            ref=ref,
            attrs=stored.model_dump(mode="json", by_alias=True),
            source_version=table_version(attrs),
            observed_at=now,
        )
        await repo.load_table(
            session,
            org_id=row.org_id,
            project_id=row.project_id,
            connection_id=row.id,
            system=row.plugin_id,
            node=node,
        )
    return {
        "status": "ok",
        "columns": len(attrs.columns),
        "rows_estimate": attrs.rows_estimate,
        "synced_at": now.isoformat(),
        "error_code": None,
        "error": None,
    }
