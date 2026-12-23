"""A connected database's tables in the graph (ADR 0013 §6): one ``table`` node per
in-scope table (``object = ref = <schema>.<table>``), its columns, marks and
sample in ``attrs``, and no edges. Every read takes the project. Writes flush; the
caller commits. A table that leaves the scope goes with ``graph.delete_object``."""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import NodeTable
from core.db.repos.graph import replace_rows

KIND = "table"


@dataclass(frozen=True)
class TableNode:
    system: str
    ref: str
    attrs: dict[str, JsonValue]
    source_version: str
    observed_at: datetime


async def load_table(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    system: str,
    node: TableNode,
) -> None:
    """Replace one table's node: the upsert on (``project_id``, ``system``, ``ref``)
    keeps its ID, so nothing that names it breaks."""
    name = node.ref.partition(".")[2]
    rows = [(node.ref, KIND, name, *[None] * 8, json.dumps(node.attrs))]
    params: dict[str, object] = {
        "org": org_id,
        "project": project_id,
        "connection": connection_id,
        "system": system,
        "object": node.ref,
        "prefix": "",
        "sha": node.source_version,
        "observed": node.observed_at,
    }
    await replace_rows(session, params, rows, [])


async def table_nodes(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    system: str | None = None,
    refs: Sequence[str] | None = None,
) -> list[TableNode]:
    """The project's table nodes, by ref: one system's, or ``refs`` only, when given."""
    query = select(
        NodeTable.system,
        NodeTable.ref,
        NodeTable.attrs,
        NodeTable.source_version,
        NodeTable.observed_at,
    ).where(NodeTable.project_id == project_id, NodeTable.kind == KIND)
    if system is not None:
        query = query.where(NodeTable.system == system)
    if refs is not None:
        query = query.where(NodeTable.ref.in_(list(refs)))
    found = await session.execute(query.order_by(NodeTable.ref))
    return [TableNode(*row) for row in found.all()]
