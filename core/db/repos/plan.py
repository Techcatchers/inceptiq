"""Planning models in the graph (ADR 0006 §3 and §6): the load, the read for
``what_it_reads`` and the risk facts, on ``node`` and ``edge``; the line items'
embeddings, on ``chunk``.

Every read takes the project, so project A's rows can't be reached with project B's ID.
A line item's attrs are validated on read with the SDK's model for its kind. Writes
flush; the caller commits.
"""

import hashlib
import json
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import cast

from pydantic import JsonValue
from sqlalchemy import ColumnElement, Float, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import ChunkTable, NodeTable
from core.db.repos.graph import replace_rows, unique_edges
from core.db.rows import (
    Loaded,
    PlanGraph,
    PlanItemFacts,
    PlanItemRow,
    PlanModelRow,
    PlanModuleRow,
)
from inceptiq_sdk import Batch
from inceptiq_sdk.planning import LineItemAttrs, PlanKind

MAX_DEPTH = 10
_READS = text("""
SELECT e.src, e.dst FROM edge e
JOIN node s ON s.id = e.src AND s.kind = 'line_item'
JOIN node d ON d.id = e.dst AND d.kind = 'line_item'
WHERE e.project_id = :project AND e.kind = 'reads'
ORDER BY e.src, e.dst
""")
_FACTS = text(f"""
WITH RECURSIVE chosen AS (
  SELECT id, ref, object, name, attrs, source_version, observed_at FROM node
  WHERE project_id = :project AND kind = 'line_item' AND ref = ANY(:refs)
), down(root, id, depth) AS (
  SELECT c.id, e.src, 1 FROM chosen c
  JOIN edge e ON e.dst = c.id AND e.kind = 'reads' AND e.project_id = :project
  UNION
  SELECT d.root, e.src, d.depth + 1 FROM down d
  JOIN edge e ON e.dst = d.id AND e.kind = 'reads' AND e.project_id = :project
  WHERE d.depth < {MAX_DEPTH}
)
SELECT c.id, c.ref, c.object, c.attrs ->> 'module', c.name,
  c.attrs ->> 'formula' IS NOT NULL,
  (SELECT count(DISTINCT id) FROM down WHERE root = c.id AND depth = 1),
  (SELECT count(DISTINCT id) FROM down WHERE root = c.id AND id <> c.id),
  (SELECT count(DISTINCT n.attrs ->> 'module') FROM down x
   JOIN node n ON n.id = x.id WHERE x.root = c.id AND x.id <> c.id),
  c.source_version, c.observed_at
FROM chosen c ORDER BY c.ref
""")  # noqa: S608 - a fixed integer, values bound


async def load_batch(  # noqa: PLR0913 - one model's identity, by name
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    system: str,
    object_: str,
    batch: Batch,
    observed_at: datetime,
) -> Loaded:
    """Replace one planning model's nodes and edges with ``batch``'s, as ``graph.load``
    does a repo's: upsert on (``project_id``, ``system``, ``ref``), delete the model's
    rows this load didn't stamp, replace its edges, drop and count an edge with a
    missing endpoint. The caller has checked the batch (every node is the model's, one
    is the model itself); the plugin's refs are stored as they are, the code-only
    columns are null, and ``source_version`` is the model node's."""
    seen = next(n for n in batch.nodes if n.ref == object_).provenance
    rows = (
        (n.ref, n.kind, n.name, *[None] * 8, json.dumps(n.attrs)) for n in batch.nodes
    )
    unique = unique_edges((e.src.ref, e.dst.ref, e.kind, e.attrs) for e in batch.edges)
    params: dict[str, object] = {
        "org": org_id,
        "project": project_id,
        "connection": connection_id,
        "system": system,
        "object": object_,
        "prefix": "",
        "sha": seen.source_version,
        "observed": observed_at,
    }
    inserted = await replace_rows(session, params, rows, unique)
    return Loaded(
        nodes=len(batch.nodes), edges=inserted, dropped_edges=len(unique) - inserted
    )


async def model_version(
    session: AsyncSession, project_id: uuid.UUID, system: str, ref: str
) -> str | None:
    """The ``source_version`` the project's graph holds for model ``ref``; ``None``
    when it holds no model node for it."""
    return await session.scalar(
        select(NodeTable.source_version).where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.kind == PlanKind.MODEL.value,
            NodeTable.ref == ref,
        )
    )


async def model_sources(
    session: AsyncSession, project_id: uuid.UUID, objects: Sequence[str]
) -> dict[str, tuple[uuid.UUID, str]]:
    """Each of ``objects`` the project's graph holds as a model → its connection and
    plugin; one it no longer holds is left out."""
    if not objects:
        return {}
    rows = await session.execute(
        select(NodeTable.object, NodeTable.connection_id, NodeTable.system).where(
            NodeTable.project_id == project_id,
            NodeTable.kind == PlanKind.MODEL.value,
            NodeTable.object.in_(objects),
        )
    )
    return {obj: (conn, system) for obj, conn, system in rows}


def chunk_text(module: str, name: str, notes: str | None, formula: str | None) -> str:
    """What a line item's embedding is of (ADR 0006 §6): ``module · name``, then its
    notes and its formula, a line each when present."""
    lines = (f"{module} · {name}", notes, formula)
    return "\n".join(line for line in lines if line)


def chunk_hash(text: str, identity: str) -> str:
    """``chunk.text_hash``: sha256 of the embedding model's identity and the text, so
    a new text or a new model re-embeds, and nothing else does."""
    return hashlib.sha256(f"{identity}\n{text}".encode()).hexdigest()


def expected_hash(name: str, attrs: dict[str, JsonValue], identity: str) -> str:
    """The ``text_hash`` a line item's chunk holds when it is current (ADR 0017 §3):
    one that differs is stale, and the next sync embeds it again."""
    item = LineItemAttrs.model_validate(attrs)
    return chunk_hash(chunk_text(item.module, name, item.notes, item.formula), identity)


def _item(node: NodeTable) -> PlanItemRow:
    attrs = LineItemAttrs.model_validate(node.attrs)
    return PlanItemRow(
        node_id=node.id,
        ref=node.ref,
        object=node.object,
        module=attrs.module,
        name=node.name,
        format=attrs.format,
        applies_to=attrs.applies_to,
        formula=attrs.formula,
        notes=attrs.notes,
    )


async def plan_graph(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    connections: Sequence[uuid.UUID] | None = None,
    objects: Sequence[str] | None = None,
) -> PlanGraph:
    """Every planning model of the project, its modules and line items, and the
    ``reads`` edges between line items. Rows exist for the models that were in scope
    when last synced: leaving the scope deletes them, a switched-off connection keeps
    them. ``connections`` keeps only those connections' rows (the switched-on ones,
    for the suggestions' digest), ``objects`` only those models' (Impact's poll);
    ``None`` is all.

    Note: the whole project per call; page it past about 20,000 line items."""
    kinds = (PlanKind.MODEL.value, PlanKind.MODULE.value, PlanKind.LINE_ITEM.value)
    query = select(NodeTable).where(
        NodeTable.project_id == project_id, NodeTable.kind.in_(kinds)
    )
    if connections is not None:
        query = query.where(NodeTable.connection_id.in_(connections))
    if objects is not None:
        query = query.where(NodeTable.object.in_(objects))
    nodes = list(await session.scalars(query.order_by(NodeTable.object, NodeTable.ref)))
    kept = {n.id for n in nodes}
    reads = [
        (src, dst)
        for src, dst in await session.execute(_READS, {"project": project_id})
        if src in kept and dst in kept
    ]
    return PlanGraph(
        models=[
            PlanModelRow(object=n.object, name=n.name, version=n.source_version)
            for n in nodes
            if n.kind == PlanKind.MODEL
        ],
        items=[_item(n) for n in nodes if n.kind == PlanKind.LINE_ITEM],
        reads=[(src, dst) for src, dst in reads],
        modules=[
            PlanModuleRow(ref=n.ref, object=n.object, name=n.name)
            for n in nodes
            if n.kind == PlanKind.MODULE
        ],
    )


async def plan_facts(
    session: AsyncSession, project_id: uuid.UUID, *, refs: Sequence[str]
) -> list[PlanItemFacts]:
    """The risk facts of the project's line items at ``refs``, computed now from the
    edges (nothing stored, so nothing goes stale). A ref that isn't one of the
    project's line items is left out."""
    if not refs:
        return []
    rows = await session.execute(_FACTS, {"project": project_id, "refs": list(refs)})
    fields = PlanItemFacts.model_fields
    return [PlanItemFacts(**dict(zip(fields, row, strict=True))) for row in rows]


type NewChunk = tuple[str, str, str, list[float]]
"""``(ref, text, text_hash, embedding)``: a line item's fresh vector."""


async def chunk_hashes(
    session: AsyncSession, project_id: uuid.UUID, system: str, refs: Sequence[str]
) -> dict[str, str]:
    """ref → the ``text_hash`` held for each of ``refs`` that has a chunk."""
    rows = await session.execute(
        select(NodeTable.ref, ChunkTable.text_hash)
        .join(ChunkTable, ChunkTable.node_id == NodeTable.id)
        .where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.ref.in_(refs),
        )
    )
    return dict(rows.all())


async def put_chunks(
    session: AsyncSession,
    project_id: uuid.UUID,
    system: str,
    chunks: Sequence[NewChunk],
) -> None:
    """Store each chunk against the project's node at its ref, replacing an older
    one. Run after the load, in its transaction: every ref is a stored node.

    Raises:
        KeyError: A ref with no node (the caller broke that order).
    """
    if not chunks:
        return
    found = await session.execute(
        select(NodeTable.ref, NodeTable.id).where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.ref.in_([c[0] for c in chunks]),
        )
    )
    ids = dict(found.all())
    rows = [
        {
            "project_id": project_id,
            "node_id": ids[ref],
            "text": body,
            "text_hash": digest,
            "embedding": vector,
        }
        for ref, body, digest, vector in chunks
    ]
    upsert = insert(ChunkTable).values(rows)
    await session.execute(
        upsert.on_conflict_do_update(
            index_elements=[ChunkTable.node_id],
            set_={
                c: upsert.excluded[c]
                for c in ("text", "text_hash", "embedding", "created_at")
            },
        )
    )


async def nearest(
    session: AsyncSession, project_id: uuid.UUID, vector: list[float], *, limit: int
) -> list[tuple[int, float]]:
    """The project's embedded line items as ``(node_id, cosine similarity)``, nearest
    first, ties by ref: an exact scan (no ANN index, migration 0006)."""
    cosine = ChunkTable.embedding.op("OPERATOR(public.<=>)", return_type=Float)
    distance = cast("ColumnElement[float]", cosine(vector))
    found = await session.execute(
        select(ChunkTable.node_id, distance)
        .join(NodeTable, NodeTable.id == ChunkTable.node_id)
        .where(ChunkTable.project_id == project_id, NodeTable.project_id == project_id)
        .order_by(distance, NodeTable.ref)
        .limit(limit)
    )
    return [(nid, 1 - d) for nid, d in found if nid is not None]
