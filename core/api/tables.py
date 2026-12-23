"""A database connection's indexed tables (ADR 0013 §6, §7; the approved connect
design's data item 6): each in-scope table's name and size for everyone; its columns
with their personal-data marks and its 5 sample rows for admins only. Read from the
stored ``table`` nodes: nothing here reaches the database."""

import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from core.api.auth.deps import CurrentAuth, is_admin
from core.api.deps import CurrentProject, DbSession
from core.api.problems import INVALID
from core.db.repos import connections
from core.db.repos import tables as repo
from core.integrations import service
from core.integrations.table_sync import StoredTable

router = APIRouter(prefix="/api", tags=["integrations"], responses=INVALID)

# The API's own names: the SDK's ``ColumnRef``, ``ColumnType`` and ``Cell`` would
# collide with the simulation's schemas of the same names in the OpenAPI contract.
type TableColumnType = Literal[
    "int", "decimal", "str", "date", "datetime", "bool", "other"
]
type SampleCell = str | int | bool | None


class TableColumnRef(BaseModel):
    table: str
    column: str


class ColumnOut(BaseModel):
    name: str
    type: TableColumnType
    """As the database holds it; a marked column keeps its type."""
    db_type: str
    nullable: bool
    comment: str | None
    references: TableColumnRef | None
    enum: list[str] | None
    values: list[str] | None
    """The code list; never for a marked column."""
    sensitive: bool
    """Marked as personal data: the admin's mark, else the suggestion."""
    suggested: bool
    """The heuristic's value (the name, or a foreign key into a marked column), so
    the page can say "Suggested" or "Changed by you"."""


class TableDetail(BaseModel):
    """What only an admin sees of a table: its columns with their marks and code
    lists, and its sample."""

    model_config = ConfigDict(serialize_by_alias=True, validate_by_name=True)

    schema_: str = Field(alias="schema")
    view: bool
    comment: str | None
    primary_key: list[str]
    columns: list[ColumnOut]
    sample: list[dict[str, SampleCell]]
    """Five rows from the last read, as read."""


class TableOut(BaseModel):
    """One in-scope table: its ref, name and size for everyone; ``detail`` for admins
    only, since column names, marks and code lists are the business's data."""

    ref: str
    name: str
    rows_estimate: int | None
    detail: TableDetail | None


def _detail(table: StoredTable) -> TableDetail:
    marked, suggested = set(table.marked), set(table.suggested)
    columns = [
        ColumnOut(
            **c.model_dump(exclude={"type", "references"}),
            type=c.type.value,
            references=TableColumnRef(**c.references.model_dump())
            if c.references
            else None,
            sensitive=c.name in marked,
            suggested=c.name in suggested,
        )
        for c in table.columns
    ]
    return TableDetail(
        schema=table.schema_,
        view=table.view,
        comment=table.comment,
        primary_key=table.primary_key,
        columns=columns,
        sample=table.sample,
    )


def _out(table: StoredTable, *, admin: bool) -> TableOut:
    return TableOut(
        ref=table.ref,
        name=table.name,
        rows_estimate=table.rows_estimate,
        detail=_detail(table) if admin else None,
    )


@router.get(
    "/projects/{project_id}/connections/{connection_id}/tables",
    operation_id="connection_tables",
)
async def tables(
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    caller: CurrentAuth,
) -> list[TableOut]:
    """The connection's in-scope tables as last read, by ref; empty before the first
    read. Anyone with access to the project sees each table's ref, name and size;
    admins also get ``detail`` (columns, marks, code lists, the sample)."""
    row = await connections.get_connection(session, project.id, connection_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such connection")
    nodes = await repo.table_nodes(
        session, project.id, system=row.plugin_id, refs=service.in_scope(row)
    )
    admin = is_admin(caller)
    return [_out(StoredTable.model_validate(n.attrs), admin=admin) for n in nodes]
