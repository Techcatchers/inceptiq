"""Ticket projects in the graph (ADR 0011 §2, §3): ``node`` rows of kind ``issue``
(ref: the issue's key) and ``component``, one ``object`` per project (the scope's ref).
No edges.

The composer reads them too: ``unattached`` and ``count_unattached`` for the Attach
picker (the project's stored issues no CR was made from yet), and ``issue_at`` for the
one it attached.

A full read replaces the project's rows; an incremental one upserts and never deletes.
Every read takes the project, so project A's rows can't be reached with project B's ID;
an issue's attrs are validated on read with the SDK's model. Writes flush; the caller
commits.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import (
    DateTime,
    and_,
    cast,
    delete,
    exists,
    func,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from core.db.cr_models import CrTable
from core.db.models import NodeTable
from inceptiq_sdk import Node
from inceptiq_sdk.tickets import IssueAttrs, TicketKind

CHUNK = 500
"""Rows per insert: 11 parameters each, well under Postgres's 65,535."""


async def load(  # noqa: PLR0913 - one project's identity, by name
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    system: str,
    object_: str,
    nodes: Sequence[Node],
    observed_at: datetime,
    full: bool,
    keep: Sequence[str] = (),
    withdrawn: Sequence[str] = (),
) -> None:
    """Upsert ``nodes`` on (``project_id``, ``system``, ``ref``), each with its own
    ``source_version``; with ``full``, delete the project's rows this load didn't
    stamp, except ``keep`` (issues the intake hasn't reached yet). Rows at
    ``withdrawn`` (issues the system now withholds) are deleted on any load. The
    caller has checked the batch: every node is a ticket kind of this project."""
    rows = [
        {
            "org_id": org_id,
            "project_id": project_id,
            "connection_id": connection_id,
            "system": system,
            "object": object_,
            "kind": n.kind,
            "ref": n.ref,
            "name": n.name,
            "attrs": n.attrs,
            "source_version": n.provenance.source_version,
            "observed_at": observed_at,
        }
        for n in nodes
    ]
    for start in range(0, len(rows), CHUNK):
        upsert = insert(NodeTable).values(rows[start : start + CHUNK])
        await session.execute(
            upsert.on_conflict_do_update(
                index_elements=[NodeTable.project_id, NodeTable.system, NodeTable.ref],
                set_={
                    c: upsert.excluded[c]
                    for c in (
                        "connection_id",
                        "object",
                        "kind",
                        "name",
                        "attrs",
                        "source_version",
                        "observed_at",
                    )
                },
            )
        )
    project = (
        NodeTable.project_id == project_id,
        NodeTable.system == system,
        NodeTable.object == object_,
    )
    if full:
        stale = (NodeTable.observed_at != observed_at, NodeTable.ref.not_in(keep))
        await session.execute(delete(NodeTable).where(*project, *stale))
    if withdrawn:
        gone = NodeTable.ref.in_(list(withdrawn))
        await session.execute(delete(NodeTable).where(*project, gone))


async def issues(
    session: AsyncSession,
    project_id: uuid.UUID,
    system: str,
    object_: str,
    refs: Sequence[str],
) -> dict[str, IssueAttrs]:
    """The stored attrs of the project's issues at ``refs``: the rows held before a
    load, for spotting edits and new comments, and for retrying a held issue with no
    network call. A ref with no row is left out."""
    if not refs:
        return {}
    found = await session.execute(
        select(NodeTable.ref, NodeTable.attrs).where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.object == object_,
            NodeTable.kind == TicketKind.ISSUE.value,
            NodeTable.ref.in_(list(refs)),
        )
    )
    return {ref: IssueAttrs.model_validate(attrs) for ref, attrs in found}


async def clashes(
    session: AsyncSession,
    project_id: uuid.UUID,
    system: str,
    object_: str,
    refs: Sequence[str],
) -> bool:
    """Whether another object (a same-keyed project on another site) already holds
    any of ``refs`` in this project."""
    if not refs:
        return False
    found = await session.scalar(
        select(NodeTable.id)
        .where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.object != object_,
            NodeTable.ref.in_(list(refs)),
        )
        .limit(1)
    )
    return found is not None


async def counts(
    session: AsyncSession, project_id: uuid.UUID, system: str, object_: str
) -> dict[str, int]:
    """How many issues and components the project holds: the connection page's
    facts."""
    found = await session.execute(
        select(NodeTable.kind, func.count())
        .where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.object == object_,
        )
        .group_by(NodeTable.kind)
    )
    held = {kind: int(n) for kind, n in found}
    return {
        "issues": held.get(TicketKind.ISSUE.value, 0),
        "components": held.get(TicketKind.COMPONENT.value, 0),
    }


@dataclass(frozen=True)
class StoredIssue:
    """One stored issue, as the composer's picker reads it (ADR 0011 §5)."""

    system: str
    connection_id: uuid.UUID
    object: str
    ref: str
    attrs: dict[str, JsonValue]
    observed_at: datetime


def _in_scope(
    project_id: uuid.UUID, scope: Sequence[tuple[str, str]]
) -> list[ColumnElement[bool]]:
    """The project's issue rows in ``scope``: ``(system, object)`` pairs the caller
    built from the connections' scopes. Every read takes the project, so another
    project's ticket is never reachable."""
    return [
        NodeTable.project_id == project_id,
        NodeTable.kind == TicketKind.ISSUE.value,
        or_(*[and_(NodeTable.system == s, NodeTable.object == o) for s, o in scope]),
    ]


def _unattached(
    project_id: uuid.UUID, scope: Sequence[tuple[str, str]]
) -> list[ColumnElement[bool]]:
    """Those of them no CR of the project was made from: the anti-join is on
    ``(project, system, key)``, the same three columns ``crs.find_external`` looks a
    ticket's CR up by when one is attached or synced."""
    made = select(CrTable.id).where(
        CrTable.project_id == NodeTable.project_id,
        CrTable.external_system == NodeTable.system,
        CrTable.external_key == NodeTable.ref,
    )
    return [*_in_scope(project_id, scope), ~exists(made)]


async def issue_at(
    session: AsyncSession,
    project_id: uuid.UUID,
    scope: Sequence[tuple[str, str]],
    key: str,
) -> IssueAttrs | None:
    """The stored issue at ``key`` within ``scope``, or ``None`` when the project
    holds none: what the composer attached, read back from the row rather than taken
    from the client."""
    if not scope:
        return None
    found = await session.scalar(
        select(NodeTable.attrs)
        .where(*_in_scope(project_id, scope), NodeTable.ref == key)
        .limit(1)
    )
    return IssueAttrs.model_validate(found) if found is not None else None


async def count_unattached(
    session: AsyncSession, project_id: uuid.UUID, scope: Sequence[tuple[str, str]]
) -> int:
    """How many of the project's stored issues in ``scope`` have no CR yet."""
    if not scope:
        return 0
    found = await session.scalar(
        select(func.count())
        .select_from(NodeTable)
        .where(*_unattached(project_id, scope))
    )
    return int(found or 0)


async def unattached(
    session: AsyncSession,
    project_id: uuid.UUID,
    scope: Sequence[tuple[str, str]],
    *,
    limit: int,
) -> list[StoredIssue]:
    """At most ``limit`` of them, the issue's own ``updated`` newest first (cast in
    the database, so a plugin's offset format can't reorder them), its key breaking
    ties."""
    if not scope:
        return []
    updated = cast(NodeTable.attrs["updated"].astext, DateTime(timezone=True))
    found = await session.execute(
        select(
            NodeTable.system,
            NodeTable.connection_id,
            NodeTable.object,
            NodeTable.ref,
            NodeTable.attrs,
            NodeTable.observed_at,
        )
        .where(*_unattached(project_id, scope))
        .order_by(updated.desc(), NodeTable.ref.desc())
        .limit(limit)
    )
    return [StoredIssue(*row) for row in found.all()]
