"""The explore stage's rows (ADR 0007 §4): one ``exploration`` per run, and the reads the
stage needs beside it. Writes flush; the caller commits."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import JsonValue
from sqlalchemy import and_, func, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.db.cr_models import AgentRunTable, CrTable, ExplorationTable
from core.db.cr_rows import AgentRunRow, ExplorationRow, MapNode, RunResult
from core.db.models import EdgeTable, NodeTable

ABANDONED = "abandoned"
"""The ``error_kind`` of a run a dead worker left open, closed by the next one."""


async def start(session: AsyncSession, org_id: uuid.UUID, cr_id: str) -> ExplorationRow:
    """Close any run of this CR a dead worker left open, then open a new one."""
    await session.execute(
        update(ExplorationTable)
        .where(ExplorationTable.cr_id == cr_id, ExplorationTable.ended_at.is_(None))
        .values(ended_at=datetime.now(UTC), outcome="error", error_kind=ABANDONED)
    )
    row = ExplorationTable(org_id=org_id, cr_id=cr_id)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return ExplorationRow.model_validate(row)


async def update_exploration(
    session: AsyncSession, exploration_id: int, **changes: JsonValue | uuid.UUID
) -> None:
    """Set ``systems``, ``impact``, ``notes``, ``baselines`` or ``agent_run_id`` on a
    run still open:
    one a cancel closed (ADR 0008 §6) is never written again."""
    await session.execute(
        update(ExplorationTable)
        .where(
            ExplorationTable.id == exploration_id, ExplorationTable.ended_at.is_(None)
        )
        .values(changes)
    )


async def finish(
    session: AsyncSession,
    exploration_id: int,
    *,
    outcome: str,
    error_kind: str | None = None,
) -> None:
    await session.execute(
        update(ExplorationTable)
        .where(ExplorationTable.id == exploration_id)
        .values(ended_at=datetime.now(UTC), outcome=outcome, error_kind=error_kind)
    )


async def list_explorations(session: AsyncSession, cr_id: str) -> list[ExplorationRow]:
    """Newest first."""
    rows = await session.scalars(
        select(ExplorationTable)
        .where(ExplorationTable.cr_id == cr_id)
        .order_by(ExplorationTable.id.desc())
    )
    return [ExplorationRow.model_validate(row) for row in rows]


async def node_ids(
    session: AsyncSession, project_id: uuid.UUID, refs: Sequence[str]
) -> dict[str, int]:
    """The stored graph's node ID of each ref (``<object>:<path>#<name>``) it holds."""
    if not refs:
        return {}
    rows = await session.execute(
        select(NodeTable.ref, NodeTable.id).where(
            NodeTable.project_id == project_id, NodeTable.ref.in_(refs)
        )
    )
    found: dict[str, int] = {}
    for ref, node_id in rows:
        found[ref] = node_id
    return found


MAP_KINDS = ("class", "function", "method")
"""The symbols a repo map lists (ADR 0016 §1); variables and the like are left out."""


async def map_nodes(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID, repo: str
) -> list[MapNode]:
    """One repo's non-test code files (JSON is data, never code) and their classes,
    functions and methods, by path and line, for LOGIQ's Linker's map (ADR 0016 §1)."""
    rows = await session.scalars(
        select(NodeTable)
        .where(
            NodeTable.project_id == project_id,
            NodeTable.connection_id == connection_id,
            NodeTable.object == repo,
            NodeTable.is_test.is_(False),
            or_(
                and_(NodeTable.kind == "file", ~NodeTable.path.endswith(".json")),
                and_(NodeTable.kind == "symbol", NodeTable.symbol_kind.in_(MAP_KINDS)),
            ),
        )
        .order_by(NodeTable.path, NodeTable.start_line, NodeTable.ref)
    )
    prefix = f"{repo}:"
    return [
        MapNode(
            path=n.path or "",
            ref=n.ref.removeprefix(prefix) if n.kind == "symbol" else None,
            symbol_kind=n.symbol_kind,
            signature=n.signature,
            docstring=n.docstring,
        )
        for n in rows
    ]


async def test_calls(
    session: AsyncSession, project_id: uuid.UUID, refs: Sequence[str]
) -> list[tuple[str, str, str]]:
    """``(test ref, its path, the ref it calls)`` for each ``calls`` edge from a test
    function into ``refs`` (``<object>:<path>#<name>``): ADR 0016 §3's call sites in
    tests, which the graph's one hop leaves out."""
    if not refs:
        return []
    src, dst = aliased(NodeTable), aliased(NodeTable)
    rows = await session.execute(
        select(src.ref, src.path, dst.ref)
        .join(EdgeTable, EdgeTable.src == src.id)
        .join(dst, EdgeTable.dst == dst.id)
        .where(
            EdgeTable.project_id == project_id,
            EdgeTable.kind == "calls",
            src.is_test.is_(True),
            dst.ref.in_(refs),
        )
        .order_by(dst.ref, src.ref)
    )
    return [(r, p or "", d) for r, p, d in rows]


async def waiting_crs(session: AsyncSession) -> list[str]:
    """The CRs the worker's reconcile re-enqueues: each ready to explore, and each
    exploring whose latest run is open or missing (a dead worker's). One whose run
    ended in an error waits for Retry; an archived one waits to be unarchived."""
    latest_open = (
        select(ExplorationTable.ended_at.is_(None))
        .where(ExplorationTable.cr_id == CrTable.id)
        .order_by(ExplorationTable.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    stuck = and_(CrTable.status == "exploring", func.coalesce(latest_open, true()))
    rows = await session.scalars(
        select(CrTable.id)
        .where(
            or_(CrTable.status == "ready_to_explore", stuck),
            CrTable.archived_at.is_(None),  # an archived CR explores nothing
        )
        .order_by(CrTable.id)
    )
    return list(rows)


async def record_run(  # noqa: PLR0913 - one column each
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    cr_id: str | None,
    agent: str,
    version: str,
    model: str,
    started_at: datetime,
    result: RunResult,
    project_id: uuid.UUID | None = None,
) -> AgentRunRow:
    """A finished run, written once: it is never open, so nothing reads it as a run
    waiting for the understand stage. A run with no CR names its project instead."""
    row = AgentRunTable(
        org_id=org_id,
        cr_id=cr_id,
        project_id=project_id,
        agent=agent,
        version=version,
        model=model,
        started_at=started_at,
        ended_at=result.ended_at or datetime.now(UTC),
        **result.model_dump(exclude={"ended_at"}),
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return AgentRunRow.model_validate(row)
