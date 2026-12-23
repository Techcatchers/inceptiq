"""The Knowledge base's reads (ADR 0017 §2, §3, §7): the node page, an entry's links and
neighbours, the grouped counts each source's health is built from, stale objects'
counts and the contract page. Every read takes the project. Nothing here writes.

Note: each read scans one project's rows (38k nodes, 120k edges locally, well
inside the 300 ms budget). A ``pg_trgm`` GIN index on ``name`` and ``ref`` and a btree
on ``(project_id, kind, lower(name), id)`` are the upgrade past about 200k nodes."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import Select, Text, func, literal, or_, select, text, tuple_
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import CrTable, ExplorationTable
from core.db.cr_rows import ContractRow
from core.db.kb_rows import (
    Direction,
    LineItem,
    LinkCount,
    Linked,
    ListedContract,
    ObjectCounts,
    ObjectKinds,
    ObjectVersion,
    StoredChunk,
    StoredNode,
)
from core.db.models import ChunkTable, EdgeTable, NodeTable
from core.db.sim_models import ContractTable

ESCAPE = "\\"
_HEURISTIC = "coalesce((e.attrs ->> 'heuristic')::boolean, false)"
_CROSS = (
    "n.language IS NOT NULL AND o.language IS NOT NULL AND n.language <> o.language"
)
_LINKS = text(f"""
SELECT 'out' AS direction, e.kind, count(*) AS total,
  count(*) FILTER (WHERE {_HEURISTIC}) AS heuristic,
  count(*) FILTER (WHERE {_CROSS}) AS cross_language
FROM edge e JOIN node n ON n.id = e.src JOIN node o ON o.id = e.dst
WHERE e.src = :id GROUP BY e.kind
UNION ALL
SELECT 'in', e.kind, count(*), count(*) FILTER (WHERE {_HEURISTIC}),
  count(*) FILTER (WHERE {_CROSS})
FROM edge e JOIN node n ON n.id = e.dst JOIN node o ON o.id = e.src
WHERE e.dst = :id GROUP BY e.kind
ORDER BY 1, 2
""")  # noqa: S608 - fixed fragments, values bound
_NEIGHBOURS = text(f"""
WITH links AS (
  SELECT 'out' AS direction, e.kind, e.dst AS other, {_HEURISTIC} AS heuristic
  FROM edge e WHERE e.src = :id
  UNION ALL
  SELECT 'in', e.kind, e.src, {_HEURISTIC} FROM edge e WHERE e.dst = :id
), ranked AS (
  SELECT l.direction, l.kind, l.heuristic, l.other,
    row_number() OVER (PARTITION BY l.direction, l.kind ORDER BY lower(n.name), n.id)
      AS rn,
    count(*) OVER (PARTITION BY l.direction, l.kind) AS total
  FROM links l JOIN node n ON n.id = l.other AND n.project_id = :project
)
SELECT direction, kind, heuristic, other, total FROM ranked WHERE rn <= :cap
ORDER BY direction, kind, rn
""")  # noqa: S608 - fixed fragments, values bound
_EDGE_COUNTS = text(f"""
SELECT n.connection_id, n.object, e.kind, count(*) AS count,
  count(*) FILTER (WHERE {_HEURISTIC}) AS heuristic,
  count(*) FILTER (WHERE e.kind = 'calls' AND {_CROSS}) AS cross_language
FROM edge e JOIN node n ON n.id = e.src JOIN node o ON o.id = e.dst
WHERE e.project_id = :project
GROUP BY n.connection_id, n.object, e.kind
ORDER BY 1, 2, 3
""")  # noqa: S608 - fixed fragments, values bound
_OBJECT_COUNTS = text("""
WITH gone AS (
  SELECT id FROM node
  WHERE project_id = :project AND connection_id = :connection AND object = :object
)
SELECT (SELECT count(*) FROM gone) AS nodes,
  (SELECT count(*) FROM edge
   WHERE src IN (SELECT id FROM gone) OR dst IN (SELECT id FROM gone)) AS edges,
  (SELECT count(*) FROM chunk WHERE node_id IN (SELECT id FROM gone)) AS chunks
""")


def contains(q: str) -> str:
    """``q`` as an ``ILIKE`` pattern that matches it literally anywhere: ``%``, ``_``
    and the escape itself escaped."""
    escaped = q.replace(ESCAPE, ESCAPE * 2).replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


def _nodes(
    project_id: uuid.UUID,
    *,
    kind: str | None,
    q: str | None,
    ref: str | None,
    connection_id: uuid.UUID | None,
    linked: tuple[int, str, Direction] | None,
) -> Select[NodeTable]:
    query = select(NodeTable).where(NodeTable.project_id == project_id)
    if kind is not None:
        query = query.where(NodeTable.kind == kind)
    if connection_id is not None:
        query = query.where(NodeTable.connection_id == connection_id)
    if ref is not None:
        query = query.where(NodeTable.ref == ref)
    if q is not None:
        pattern = contains(q)
        columns = (
            NodeTable.name,
            NodeTable.ref,
            NodeTable.path,
            NodeTable.signature,
            func.jsonb_extract_path_text(NodeTable.attrs, "formula", type_=Text),
        )
        query = query.where(or_(*(c.ilike(pattern, escape=ESCAPE) for c in columns)))
    if linked is not None:
        node_id, edge, direction = linked
        near, far = (EdgeTable.src, EdgeTable.dst)
        if direction == "in":
            near, far = far, near
        hop = select(far).where(near == node_id, EdgeTable.kind == edge)
        query = query.where(NodeTable.id.in_(hop))
    return query


async def node_page(  # noqa: PLR0913 - the page's filters, by name
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    kind: str | None = None,
    q: str | None = None,
    ref: str | None = None,
    connection_id: uuid.UUID | None = None,
    linked: tuple[int, str, Direction] | None = None,
    after: tuple[str, int] | None = None,
    limit: int = 50,
) -> tuple[list[StoredNode], int, tuple[str, int] | None]:
    """One page by ``(lower(name), id)`` after ``after``, the filtered total, and the
    next page's ``after`` (null on the last). The sort key is Postgres's own
    ``lower(name)``, never Python's, so a cursor resumes where the page ended."""
    query = _nodes(
        project_id, kind=kind, q=q, ref=ref, connection_id=connection_id, linked=linked
    )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    lowered = func.lower(NodeTable.name)
    if after is not None:
        key = tuple_(lowered, NodeTable.id)
        query = query.where(key > tuple_(literal(after[0]), literal(after[1])))
    paged = query.add_columns(lowered).order_by(lowered, NodeTable.id).limit(limit + 1)
    rows = list(await session.execute(paged))
    found = [StoredNode.model_validate(n) for n, _ in rows[:limit]]
    more = len(rows) > limit
    return found, total or 0, (rows[limit - 1][1], found[-1].id) if more else None


async def get_node(
    session: AsyncSession, project_id: uuid.UUID, node_id: int
) -> StoredNode | None:
    row = await session.scalar(
        select(NodeTable).where(
            NodeTable.project_id == project_id, NodeTable.id == node_id
        )
    )
    return StoredNode.model_validate(row) if row else None


async def links(session: AsyncSession, node_id: int) -> list[LinkCount]:
    """The node's links by direction and kind (the caller loaded it through its
    project). Both ends of an edge are always the same project's."""
    rows = await session.execute(_LINKS, {"id": node_id})
    return [LinkCount.model_validate(r) for r in rows]


async def chunk(session: AsyncSession, node_id: int) -> StoredChunk | None:
    row = await session.scalar(select(ChunkTable).where(ChunkTable.node_id == node_id))
    return StoredChunk.model_validate(row) if row else None


async def neighbours(
    session: AsyncSession, project_id: uuid.UUID, node_id: int, cap: int
) -> list[Linked]:
    """One hop each way, at most ``cap`` per (direction, kind), each group's total."""
    rows = list(
        await session.execute(
            _NEIGHBOURS, {"id": node_id, "project": project_id, "cap": cap}
        )
    )
    ids = [r.other for r in rows]
    nodes = {
        n.id: StoredNode.model_validate(n)
        for n in await session.scalars(select(NodeTable).where(NodeTable.id.in_(ids)))
    }
    return [
        Linked(
            direction=r.direction,
            kind=r.kind,
            total=r.total,
            heuristic=r.heuristic,
            node=nodes[r.other],
        )
        for r in rows
    ]


async def node_counts(
    session: AsyncSession, project_id: uuid.UUID
) -> list[ObjectKinds]:
    rows = await session.execute(
        select(
            NodeTable.connection_id,
            NodeTable.object,
            NodeTable.kind,
            func.count().label("count"),
        )
        .where(NodeTable.project_id == project_id)
        .group_by(NodeTable.connection_id, NodeTable.object, NodeTable.kind)
    )
    return [ObjectKinds.model_validate(r) for r in rows]


async def edge_counts(
    session: AsyncSession, project_id: uuid.UUID
) -> list[ObjectKinds]:
    """Edges by their ``src`` node's connection and object, and by kind: with the
    name-only ones, and the ``calls`` between two languages."""
    rows = await session.execute(_EDGE_COUNTS, {"project": project_id})
    return [ObjectKinds.model_validate(r) for r in rows]


async def versions(session: AsyncSession, project_id: uuid.UUID) -> list[ObjectVersion]:
    """Each object's nodes by ``source_version``, with the latest ``observed_at``."""
    rows = await session.execute(
        select(
            NodeTable.connection_id,
            NodeTable.object,
            NodeTable.source_version.label("version"),
            func.count().label("nodes"),
            func.max(NodeTable.observed_at).label("observed_at"),
        )
        .where(NodeTable.project_id == project_id)
        .group_by(NodeTable.connection_id, NodeTable.object, NodeTable.source_version)
        .order_by(func.count().desc())
    )
    return [ObjectVersion.model_validate(r) for r in rows]


async def line_items(session: AsyncSession, project_id: uuid.UUID) -> list[LineItem]:
    """Every line item, with its chunk's ``text_hash`` (null: not embedded)."""
    rows = await session.execute(
        select(
            NodeTable.connection_id,
            NodeTable.object,
            NodeTable.name,
            NodeTable.attrs,
            ChunkTable.text_hash,
        )
        .outerjoin(ChunkTable, ChunkTable.node_id == NodeTable.id)
        .where(NodeTable.project_id == project_id, NodeTable.kind == "line_item")
    )
    return [LineItem.model_validate(r) for r in rows]


async def chunk_total(session: AsyncSession, project_id: uuid.UUID) -> int:
    found = await session.scalar(
        select(func.count()).where(ChunkTable.project_id == project_id)
    )
    return found or 0


async def object_counts(
    session: AsyncSession,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    objects: Sequence[str],
) -> dict[str, ObjectCounts]:
    """What deleting each of ``objects`` removes; an object with no nodes is left
    out."""
    found: dict[str, ObjectCounts] = {}
    for object_ in dict.fromkeys(objects):
        params = {"project": project_id, "connection": connection_id, "object": object_}
        row = (await session.execute(_OBJECT_COUNTS, params)).one()
        if row.nodes:
            found[object_] = ObjectCounts(
                nodes=row.nodes, edges=row.edges, chunks=row.chunks
            )
    return found


type ContractKey = tuple[datetime, str, int]
"""A contract version's place in the list: its CR's ``created_at``, the CR, the
version."""


def _contracts(
    project_id: uuid.UUID, q: str | None
) -> Select[ContractTable, str, datetime]:
    query = (
        select(ContractTable, CrTable.title, CrTable.created_at)
        .join(CrTable, CrTable.id == ContractTable.cr_id)
        .where(CrTable.project_id == project_id)
    )
    if q is not None:
        pattern = contains(q)
        query = query.where(
            or_(
                CrTable.id.ilike(pattern, escape=ESCAPE),
                CrTable.title.ilike(pattern, escape=ESCAPE),
            )
        )
    return query


async def contract_page(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    q: str | None = None,
    after: ContractKey | None = None,
    limit: int = 50,
) -> tuple[list[ListedContract], int, ContractKey | None]:
    """The project's contract versions, newest CR first, each CR's newest version
    first; the filtered total; and the next page's ``after`` (null on the last)."""
    query = _contracts(project_id, q)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    if after is not None:
        key = tuple_(CrTable.created_at, ContractTable.cr_id, ContractTable.version)
        query = query.where(key < tuple_(*(literal(v) for v in after)))
    order = (
        CrTable.created_at.desc(),
        ContractTable.cr_id.desc(),
        ContractTable.version.desc(),
    )
    rows = list(await session.execute(query.order_by(*order).limit(limit + 1)))
    found = [
        ListedContract(contract=ContractRow.model_validate(c), title=title)
        for c, title, _ in rows[:limit]
    ]
    if len(rows) <= limit:
        return found, total or 0, None
    last = found[-1].contract
    return found, total or 0, (rows[limit - 1][2], last.cr_id, last.version)


async def contracts(session: AsyncSession, project_id: uuid.UUID) -> list[ContractRow]:
    """Every contract version of the project's CRs: "Used in"'s input."""
    rows = await session.scalars(
        select(ContractTable)
        .join(CrTable, CrTable.id == ContractTable.cr_id)
        .where(CrTable.project_id == project_id)
        .order_by(ContractTable.cr_id, ContractTable.version)
    )
    return [ContractRow.model_validate(r) for r in rows]


async def signed_contracts(session: AsyncSession, project_id: uuid.UUID) -> int:
    found = await session.scalar(
        select(func.count())
        .select_from(ContractTable)
        .join(CrTable, CrTable.id == ContractTable.cr_id)
        .where(CrTable.project_id == project_id, ContractTable.status == "signed")
    )
    return found or 0


async def latest_impacts(
    session: AsyncSession, project_id: uuid.UUID
) -> list[tuple[str, str, list[JsonValue]]]:
    """``(cr_id, title, impact)`` of each project CR's latest ``ok`` exploration that
    mapped one."""
    rows = await session.execute(
        select(ExplorationTable.cr_id, CrTable.title, ExplorationTable.impact)
        .join(CrTable, CrTable.id == ExplorationTable.cr_id)
        .where(
            CrTable.project_id == project_id,
            ExplorationTable.outcome == "ok",
            ExplorationTable.impact.is_not(None),
        )
        .ext(distinct_on(ExplorationTable.cr_id))
        .order_by(ExplorationTable.cr_id, ExplorationTable.id.desc())
    )
    return [(cr_id, title, list(impact or ())) for cr_id, title, impact in rows]
