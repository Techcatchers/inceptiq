"""Starter suggestions (ADR 0009 §5) and the graph reads their digest needs.

Every read takes the project, so project A's rows can't be reached with project B's
ID. Writes flush; the caller commits.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from pydantic import JsonValue
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import AgentRunTable, SuggestionTable
from core.db.cr_rows import AgentRunRow, Json, NewSuggestion, SuggestionRow
from core.db.models import NodeTable
from core.db.rows import CodeFileRow, CodeSymbolRow

_CALLABLE = ("function", "method")


def _count(value: object) -> int | None:
    return value if isinstance(value, int) else None


async def code_files(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    connections: Sequence[uuid.UUID] | None = None,
) -> list[CodeFileRow]:
    """Every non-test file of the project's repos, with its churn and fix counts and
    its functions' signatures and call sites, by ref. No body, author or message.
    ``connections`` keeps only those connections' rows; ``None`` is all.

    Note: every file and function of the project per call; rank in SQL if a
    project's repos pass about 50,000 functions."""
    query = select(
        NodeTable.kind,
        NodeTable.ref,
        NodeTable.object,
        NodeTable.path,
        NodeTable.signature,
        NodeTable.attrs,
    ).where(
        NodeTable.project_id == project_id,
        NodeTable.is_test.is_(False),
        (NodeTable.kind == "file")
        | ((NodeTable.kind == "symbol") & NodeTable.symbol_kind.in_(_CALLABLE)),
    )
    if connections is not None:
        query = query.where(NodeTable.connection_id.in_(connections))
    rows = await session.execute(query.order_by(NodeTable.ref))
    files: list[tuple[str, str, str, dict[str, JsonValue]]] = []
    symbols: dict[tuple[str, str], list[CodeSymbolRow]] = defaultdict(list)
    for kind, ref, object_, path, signature, attrs in rows:
        if path is None:  # pragma: no cover - ck_node_code_columns holds it
            continue
        if kind == "file":
            files.append((ref, object_, path, attrs))
            continue
        symbols[object_, path].append(
            CodeSymbolRow(
                ref=ref, signature=signature, call_sites=_count(attrs.get("call_sites"))
            )
        )
    return [
        CodeFileRow(
            ref=ref,
            object=object_,
            path=path,
            churn_365d=_count(attrs.get("churn_365d")),
            fix_commits_365d=_count(attrs.get("fix_commits_365d")),
            symbols=symbols[object_, path],
        )
        for ref, object_, path, attrs in files
    ]


async def live_refs(
    session: AsyncSession, project_id: uuid.UUID, refs: Iterable[str]
) -> set[str]:
    """Those of ``refs`` that are a node of the project now."""
    wanted = sorted(set(refs))
    if not wanted:
        return set()
    found = await session.scalars(
        select(NodeTable.ref).where(
            NodeTable.project_id == project_id, NodeTable.ref.in_(wanted)
        )
    )
    return set(found)


def cited_refs(cites: Sequence[Json]) -> frozenset[str]:
    return frozenset(str(c.get("ref")) for c in cites)


async def stored_snapshot(session: AsyncSession, project_id: uuid.UUID) -> Json | None:
    """The graph version the project's newest suggestions were made from."""
    return await session.scalar(
        select(SuggestionTable.snapshot)
        .where(SuggestionTable.project_id == project_id)
        .order_by(SuggestionTable.created_at.desc(), SuggestionTable.id.desc())
        .limit(1)
    )


async def replace(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    agent_run_id: uuid.UUID,
    snapshot: Json,
    new: Sequence[NewSuggestion],
) -> int:
    """Delete the project's suggestions nobody used or dismissed, then insert ``new``,
    leaving out each one with the same ``change_type`` and set of cited refs as a
    dismissed one (ADR 0009 §5). Returns how many were left out that way."""
    await session.execute(
        delete(SuggestionTable).where(
            SuggestionTable.project_id == project_id,
            SuggestionTable.used_at.is_(None),
            SuggestionTable.dismissed_at.is_(None),
        )
    )
    dismissed = await session.execute(
        select(SuggestionTable.change_type, SuggestionTable.cites).where(
            SuggestionTable.project_id == project_id,
            SuggestionTable.dismissed_at.is_not(None),
        )
    )
    gone = {(kind, cited_refs(cites)) for kind, cites in dismissed}  # pyright: ignore[reportArgumentType] - JSONB holds the cites as written
    kept = [s for s in new if (s.change_type, cited_refs(s.cites)) not in gone]
    session.add_all(
        SuggestionTable(
            org_id=org_id,
            project_id=project_id,
            agent_run_id=agent_run_id,
            snapshot=snapshot,
            **s.model_dump(),
        )
        for s in kept
    )
    await session.flush()
    return len(new) - len(kept)


async def listed(session: AsyncSession, project_id: uuid.UUID) -> list[SuggestionRow]:
    """What Home shows: neither used nor dismissed, and every cited ref still a node of
    the project (a scope change or a disconnect since hides it), oldest first."""
    rows = list(
        await session.scalars(
            select(SuggestionTable)
            .where(
                SuggestionTable.project_id == project_id,
                SuggestionTable.used_at.is_(None),
                SuggestionTable.dismissed_at.is_(None),
            )
            .order_by(SuggestionTable.id)
        )
    )
    found = [SuggestionRow.model_validate(r) for r in rows]
    live = await live_refs(
        session, project_id, (r for s in found for r in cited_refs(s.cites))
    )
    return [s for s in found if cited_refs(s.cites) <= live]


async def _stamp(
    session: AsyncSession, project_id: uuid.UUID, suggestion_id: uuid.UUID, column: str
) -> bool:
    stamped = getattr(SuggestionTable, column)
    result = await session.execute(
        update(SuggestionTable)
        .where(
            SuggestionTable.project_id == project_id,
            SuggestionTable.id == suggestion_id,
        )
        .values({column: func.coalesce(stamped, datetime.now(UTC))})
        .returning(SuggestionTable.id)
    )
    return result.first() is not None


async def dismiss(
    session: AsyncSession, project_id: uuid.UUID, suggestion_id: uuid.UUID
) -> bool:
    """Set ``dismissed_at`` once; false when the project has no such suggestion."""
    return await _stamp(session, project_id, suggestion_id, "dismissed_at")


async def undismiss(
    session: AsyncSession, project_id: uuid.UUID, suggestion_id: uuid.UUID
) -> bool:
    """Clear ``dismissed_at`` (Undo): it shows again and counts as not dismissed, so
    the next run replaces it like any other. False when the project has no such
    suggestion."""
    result = await session.execute(
        update(SuggestionTable)
        .where(
            SuggestionTable.project_id == project_id,
            SuggestionTable.id == suggestion_id,
        )
        .values(dismissed_at=None)
        .returning(SuggestionTable.id)
    )
    return result.first() is not None


async def mark_used(
    session: AsyncSession, project_id: uuid.UUID, suggestion_id: uuid.UUID
) -> bool:
    """Set ``used_at`` once; false when the project has no such suggestion."""
    return await _stamp(session, project_id, suggestion_id, "used_at")


async def last_run(
    session: AsyncSession, project_id: uuid.UUID, agent: str
) -> tuple[AgentRunRow, bool] | None:
    """The project's latest run of ``agent`` with no CR (the Suggester's) and whether
    any suggestion was stored from it; ``None`` before the first."""
    row = await session.scalar(
        select(AgentRunTable)
        .where(
            AgentRunTable.project_id == project_id,
            AgentRunTable.cr_id.is_(None),
            AgentRunTable.agent == agent,
        )
        .order_by(AgentRunTable.started_at.desc(), AgentRunTable.id.desc())
        .limit(1)
    )
    if row is None:
        return None
    stored = await session.scalar(
        select(exists().where(SuggestionTable.agent_run_id == row.id))
    )
    return AgentRunRow.model_validate(row), bool(stored)
