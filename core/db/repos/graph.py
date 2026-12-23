"""The graph (ADR 0005 §2, §4 and §6; ADR 0006 §3): ``node``, ``edge`` and
``code_author``, for repos and planning models alike.

Every read takes the project, so project A's nodes can't be reached with project B's ID.
Writes flush; the caller commits. The load is one transaction per repo: ``COPY`` into
temp tables, upsert nodes on (``project_id``, ``system``, ``ref``) so IDs survive a
sync, delete the repo's nodes this load didn't touch, then replace its edges. A planning
model loads the same way (``plan.load_batch``), one transaction per model.
"""

import json
import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, cast

from pydantic import AwareDatetime, BaseModel, JsonValue
from sqlalchemy import CursorResult, delete, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import CodeAuthorTable, NodeTable, PersonTable
from core.db.rows import (
    AuthorFact,
    AuthorStatus,
    FileFacts,
    Loaded,
    Neighbour,
    NewAuthor,
    NewEdge,
    NewNode,
    SymbolFacts,
)

_NODE_COLUMNS = (
    "kind, name, symbol_kind, path, start_line, end_line, signature, docstring,"
    " language, is_test, attrs"
)
_TEMP = """
DROP TABLE IF EXISTS pg_temp.node_in, pg_temp.edge_in;
CREATE TEMP TABLE node_in (ref text, kind text, name text, symbol_kind text, path text,
  start_line int, end_line int, signature text, docstring text, language text,
  is_test bool, attrs jsonb) ON COMMIT DROP;
CREATE TEMP TABLE edge_in (src text, dst text, kind text, attrs jsonb) ON COMMIT DROP;
"""
_UPSERT = text(f"""
INSERT INTO node (org_id, project_id, connection_id, system, object, ref,
  {_NODE_COLUMNS}, source_version, observed_at)
SELECT :org, :project, :connection, :system, :object, :prefix || ref,
  {_NODE_COLUMNS}, :sha, :observed FROM node_in
ON CONFLICT (project_id, system, ref) DO UPDATE SET
  connection_id = excluded.connection_id, kind = excluded.kind, name = excluded.name,
  symbol_kind = excluded.symbol_kind, path = excluded.path,
  start_line = excluded.start_line, end_line = excluded.end_line,
  signature = excluded.signature, docstring = excluded.docstring,
  language = excluded.language, is_test = excluded.is_test, attrs = excluded.attrs,
  source_version = excluded.source_version, observed_at = excluded.observed_at
""")  # noqa: S608 - fixed column names, values bound
_REPO = "project_id = :project AND system = :system AND object = :object"
_STALE = text(f"DELETE FROM node WHERE {_REPO} AND observed_at <> :observed")  # noqa: S608
_EDGES_OUT = text(f"DELETE FROM edge WHERE src IN (SELECT id FROM node WHERE {_REPO})")  # noqa: S608
_EDGES_IN = text("""
INSERT INTO edge (project_id, src, dst, kind, attrs, source_version)
SELECT :project, s.id, d.id, e.kind, e.attrs, :sha
FROM edge_in e
JOIN node s ON s.project_id = :project AND s.system = :system
  AND s.ref = :prefix || e.src
JOIN node d ON d.project_id = :project AND d.system = :system
  AND d.ref = :prefix || e.dst
ON CONFLICT DO NOTHING
""")
_HOP = """
SELECT n.id, n.ref, n.name, n.symbol_kind, n.path, n.start_line, n.end_line,
  n.signature, '{why}' AS why, c.ref AS via,
  coalesce((e.attrs ->> 'heuristic')::boolean, false) AS heuristic
FROM chosen c JOIN edge e ON e.{near} = c.id AND e.kind = '{kind}'
JOIN node n ON n.id = e.{far}
WHERE n.project_id = :project AND n.kind = 'symbol' AND NOT n.is_test
"""
_NEIGHBOURS = text(
    "WITH chosen AS (SELECT id, ref FROM node"  # noqa: S608 - fixed fragments, values bound
    " WHERE project_id = :project AND ref = ANY(:refs))"
    + " UNION ALL ".join(
        _HOP.format(why=why, near=near, kind=kind, far=far)
        for why, near, kind, far in (
            ("called_by", "dst", "calls", "src"),  # its callers
            ("calls", "src", "calls", "dst"),  # its callees
            ("contains", "dst", "contains", "src"),  # its class
        )
    )
    + " ORDER BY via, why, ref"
)
_AMONG = text("""
SELECT DISTINCT s.ref, d.ref FROM edge e
JOIN node s ON s.id = e.src AND s.project_id = :project AND s.ref = ANY(:refs)
JOIN node d ON d.id = e.dst AND d.project_id = :project AND d.ref = ANY(:refs)
WHERE e.project_id = :project AND e.kind = :kind AND s.id <> d.id
ORDER BY s.ref, d.ref
""")
_OWNING = {"member", "external_accountable"}


async def upsert_authors(
    session: AsyncSession, org_id: uuid.UUID, authors: Sequence[NewAuthor]
) -> dict[str, int]:
    """One row per author; returns ``identity_key`` → ``code_author.id``. A matched
    person makes an ``unknown`` author ``member`` (``decided_by`` null); a decided
    status is never overwritten.

    Note: one INSERT for every author; chunk it if a repo ever has over 16K."""
    if not authors:
        return {}
    stmt = insert(CodeAuthorTable).values(
        [
            {
                "org_id": org_id,
                "identity_key": a.identity_key,
                "display_name": a.display_name,
                "status": "member" if a.person_id else "unknown",
                "person_id": a.person_id,
            }
            for a in authors
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["org_id", "identity_key"],
        set_={
            "display_name": stmt.excluded.display_name,
            "status": text(
                "CASE WHEN code_author.status = 'unknown'"
                " AND excluded.person_id IS NOT NULL"
                " THEN 'member' ELSE code_author.status END"
            ),
            "person_id": text(
                "CASE WHEN code_author.status = 'unknown'"
                " AND excluded.person_id IS NOT NULL"
                " THEN excluded.person_id ELSE code_author.person_id END"
            ),
        },
    ).returning(CodeAuthorTable.identity_key, CodeAuthorTable.id)
    return dict((await session.execute(stmt)).all())


type NodeRow = tuple[object, ...]
type EdgeRow = tuple[str, str, str, dict[str, JsonValue]]


async def replace_rows(
    session: AsyncSession,
    params: dict[str, object],
    nodes: Iterable[NodeRow],
    edges: Sequence[EdgeRow],
) -> int:
    """``COPY`` the rows in, upsert the nodes, delete the object's nodes this load
    didn't stamp, replace its edges. ``nodes`` are ``(ref, *_NODE_COLUMNS)`` and refs
    are stored as ``prefix || ref``. Returns how many edges were stored."""
    raw = await (await session.connection()).get_raw_connection()
    pg = raw.driver_connection  # psycopg's AsyncConnection, in this transaction
    if pg is None:  # pragma: no cover - an open session always has one
        msg = "no driver connection"
        raise RuntimeError(msg)
    async with pg.cursor() as cur:
        await cur.execute(_TEMP)
        async with cur.copy(f"COPY node_in (ref, {_NODE_COLUMNS}) FROM STDIN") as cp:
            for row in nodes:
                await cp.write_row(row)
        async with cur.copy("COPY edge_in (src, dst, kind, attrs) FROM STDIN") as cp:
            for src, dst, kind, attrs in edges:
                await cp.write_row((src, dst, kind, json.dumps(attrs)))
    scope = {k: params[k] for k in ("project", "system", "object")}
    await session.execute(_UPSERT, params)
    await session.execute(_STALE, scope | {"observed": params["observed"]})
    await session.execute(_EDGES_OUT, scope)
    edge_params = scope | {"sha": params["sha"], "prefix": params["prefix"]}
    result = await session.execute(_EDGES_IN, edge_params)
    return cast("CursorResult[Any]", result).rowcount


def unique_edges(edges: Iterable[EdgeRow]) -> list[EdgeRow]:
    """One row per (src, dst, kind), so dropped_edges counts only missing endpoints."""
    return list({e[:3]: e for e in edges}.values())


async def load(  # noqa: PLR0913 - one repo's identity, by name
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    system: str,
    object_: str,
    sha: str,
    observed_at: datetime,
    nodes: Sequence[NewNode],
    edges: Sequence[NewEdge],
) -> Loaded:
    """Replace one repo's nodes and edges with this sync's. ``observed_at`` must be new
    for each load: the repo's nodes not stamped with it are deleted."""
    unique = unique_edges(
        (e.src, e.dst, e.kind, {"heuristic": True} if e.heuristic else {})
        for e in edges
    )
    rows = (
        (*n.model_dump(exclude={"attrs"}).values(), json.dumps(n.attrs)) for n in nodes
    )
    params: dict[str, object] = {
        "org": org_id,
        "project": project_id,
        "connection": connection_id,
        "system": system,
        "object": object_,
        "prefix": f"{object_}:",
        "sha": sha,
        "observed": observed_at,
    }
    inserted = await replace_rows(session, params, rows, unique)
    return Loaded(
        nodes=len(nodes), edges=inserted, dropped_edges=len(unique) - inserted
    )


async def delete_object(
    session: AsyncSession, project_id: uuid.UUID, system: str, object_: str
) -> int:
    """Delete one repo's or planning model's nodes (and, by cascade, its edges): it
    left the scope."""
    result = await session.execute(
        delete(NodeTable)
        .where(
            NodeTable.project_id == project_id,
            NodeTable.system == system,
            NodeTable.object == object_,
        )
        .returning(NodeTable.id)
    )
    return len(result.all())


async def neighbours(
    session: AsyncSession, project_id: uuid.UUID, refs: Sequence[str]
) -> list[Neighbour]:
    """Step 2 of ``what_it_touches``: each chosen function's callers, callees and
    containing class, one hop, test nodes left out. ``refs`` carry the object."""
    if not refs:
        return []
    rows = await session.execute(_NEIGHBOURS, {"project": project_id, "refs": refs})
    fields = Neighbour.model_fields
    return [Neighbour(**dict(zip(fields, row, strict=True))) for row in rows]


async def edges_among(
    session: AsyncSession, project_id: uuid.UUID, kind: str, refs: Sequence[str]
) -> list[tuple[str, str]]:
    """The project's ``kind`` edges (``calls``, ``reads``) whose ends are both in
    ``refs``, as ``(src ref, dst ref)``, sorted."""
    if not refs:
        return []
    rows = await session.execute(
        _AMONG, {"project": project_id, "kind": kind, "refs": list(refs)}
    )
    return [(src, dst) for src, dst in rows]


class _TopAuthor(BaseModel):
    author_id: int
    commits: int


class _FileAttrs(BaseModel):
    """§6's file attrs as stored; an absent key reads as ``None``."""

    churn_365d: int | None = None
    fix_commits_365d: int | None = None
    owner_teams: list[str] | None = None
    top_authors: list[_TopAuthor] = []
    test_files: list[str] | None = None
    measured_at: AwareDatetime | None = None
    commit: str | None = None


async def _authors(
    session: AsyncSession, org_id: uuid.UUID, ids: set[int]
) -> dict[int, tuple[CodeAuthorTable, str | None]]:
    """``code_author`` rows by ID, each with its person's login."""
    rows = await session.execute(
        select(CodeAuthorTable, PersonTable.login)
        .outerjoin(PersonTable, PersonTable.id == CodeAuthorTable.person_id)
        .where(CodeAuthorTable.org_id == org_id, CodeAuthorTable.id.in_(ids))
    )
    return {author.id: (author, login) for author, login in rows}


def _symbol(node: NodeTable) -> SymbolFacts:
    sites = node.attrs.get("call_sites")
    return SymbolFacts(
        node_id=node.id,
        ref=node.ref,
        name=node.name,
        call_sites=sites if isinstance(sites, int) else None,
        commit=str(node.attrs.get("commit") or node.source_version),
    )


async def impact_facts(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    paths: Sequence[str] = (),
    symbol_ids: Sequence[int] = (),
) -> list[FileFacts]:
    """The §6 facts of the files at ``paths`` (in any of the project's repos) and of
    the files holding ``symbol_ids``, each with those symbols. ``owner_teams`` is
    resolved here, as an author's status changes after a sync."""
    symbols = list(
        await session.scalars(
            select(NodeTable).where(
                NodeTable.project_id == project_id,
                NodeTable.kind == "symbol",
                NodeTable.id.in_(symbol_ids),
            )
        )
    )
    homes = [(s.system, s.object, s.path) for s in symbols]
    where = NodeTable.path.in_(paths)
    if homes:
        where |= tuple_(NodeTable.system, NodeTable.object, NodeTable.path).in_(homes)
    files = list(
        await session.scalars(
            select(NodeTable)
            .where(NodeTable.project_id == project_id, NodeTable.kind == "file", where)
            .order_by(NodeTable.object, NodeTable.path)
        )
    )
    parsed = [_FileAttrs.model_validate(f.attrs) for f in files]
    ids = {a.author_id for p in parsed for a in p.top_authors}
    found = await _authors(session, files[0].org_id, ids) if ids and files else {}
    out: list[FileFacts] = []
    for f, attrs in zip(files, parsed, strict=True):
        authors = [
            AuthorFact(
                author_id=a.author_id,
                display_name=found[a.author_id][0].display_name,
                status=found[a.author_id][0].status,  # pyright: ignore[reportArgumentType] - the CHECK holds it
                person_id=found[a.author_id][0].person_id,
                commits=a.commits,
            )
            for a in attrs.top_authors
            if a.author_id in found
        ]
        owners = attrs.owner_teams or sorted(
            found[a.author_id][1] or a.display_name
            for a in authors
            if a.status in _OWNING
        )
        out.append(
            FileFacts(
                object=f.object,
                path=f.path,  # pyright: ignore[reportArgumentType] - ck_node_code_columns holds it
                **attrs.model_dump(include={"churn_365d", "fix_commits_365d"}),
                owner_teams=owners or None,
                authors=authors,
                test_files=attrs.test_files,
                measured_at=attrs.measured_at,
                commit=attrs.commit,
                symbols=[
                    _symbol(s)
                    for s in symbols
                    if (s.system, s.object, s.path) == (f.system, f.object, f.path)
                ],
            )
        )
    return out


async def set_author_status(  # noqa: PLR0913 - the decision's parts, by name
    session: AsyncSession,
    org_id: uuid.UUID,
    author_id: int,
    *,
    status: AuthorStatus,
    person_id: uuid.UUID | None,
    decided_by: uuid.UUID | None,
    decided_at: datetime,
    decision_id: str | None,
) -> bool:
    """Record the answer to ``code.author_membership.<author_id>``. False when the
    org has no such author.

    Raises:
        ValueError: ``member`` without a person, or a person with another status.
    """
    if (status == "member") != (person_id is not None):
        msg = "a person is given exactly when the status is member"
        raise ValueError(msg)
    result = await session.execute(
        update(CodeAuthorTable)
        .where(CodeAuthorTable.org_id == org_id, CodeAuthorTable.id == author_id)
        .values(
            status=status,
            person_id=person_id,
            decided_by=decided_by,
            decided_at=decided_at,
            decision_id=decision_id,
        )
        .returning(CodeAuthorTable.id)
    )
    return result.first() is not None
