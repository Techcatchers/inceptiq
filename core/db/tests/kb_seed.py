"""Raw-SQL helpers for QA's Knowledge base tests (ADR 0017), here because SQLAlchemy
stays in ``core.db`` (the import contract): a project's index bulk-seeded at the local
data's size, a connection's stored secrets set, and a decision's expiry moved."""

import uuid
from datetime import datetime

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import DecisionTable

SYMBOLS, FILES, ITEMS, MODULES = 29_000, 4_000, 3_200, 367
_NODES = text("""
INSERT INTO node (org_id, project_id, connection_id, system, object, kind, ref, name,
  symbol_kind, path, start_line, end_line, signature, language, is_test, attrs,
  source_version, observed_at)
SELECT :org, :project, :connection, 'toy', :object, :kind,
  :object || ':' || :kind || '/' || i, :prefix || substr(md5(i::text), 1, 10) || '_' || i,
  CASE WHEN :code THEN 'function' END, CASE WHEN :code THEN 'p' || (i % 400) || '.py' END,
  CASE WHEN :code THEN 1 END, CASE WHEN :code THEN 9 END,
  CASE WHEN :code THEN 'def f' || i || '(deal, credits)' END,
  CASE WHEN :code THEN (CASE WHEN i % 3 = 0 THEN 'typescript' ELSE 'python' END) END,
  CASE WHEN :code THEN false END,
  CASE WHEN :code THEN '{}'::jsonb ELSE jsonb_build_object('module', 'Payouts', 'format', 'Number',
    'formula', 'SUM(x' || i || ')') END,
  'p1', now()
FROM generate_series(1, :n) AS i
""")
_EDGES = text("""
INSERT INTO edge (project_id, src, dst, kind, attrs, source_version)
SELECT :project, a.id, b.id, 'calls',
  CASE WHEN a.id % 5 = 0 THEN '{"heuristic": true}'::jsonb ELSE '{}'::jsonb END, 'p1'
FROM node a JOIN node b ON b.project_id = a.project_id AND b.kind = 'symbol'
  AND b.id IN (a.id + 1, a.id + 7, a.id + 31)
WHERE a.project_id = :project AND a.kind = 'symbol'
ON CONFLICT DO NOTHING
""")
_CONTAINS = text("""
INSERT INTO edge (project_id, src, dst, kind, attrs, source_version)
SELECT :project, f.id, s.id, 'contains', '{}'::jsonb, 'p1'
FROM node s JOIN node f ON f.project_id = s.project_id AND f.kind = 'file'
  AND f.ref = :fileref || (1 + s.id % :files)
WHERE s.project_id = :project AND s.kind = 'symbol'
""")
_HUB = text("""
INSERT INTO edge (project_id, src, dst, kind, attrs, source_version)
SELECT :project, s.id, :hub, 'calls', '{}'::jsonb, 'p1' FROM node s
WHERE s.project_id = :project AND s.kind = 'symbol' AND s.id <> :hub
ORDER BY s.id LIMIT 4000
ON CONFLICT DO NOTHING
""")
_CHUNKS = text("""
INSERT INTO chunk (project_id, node_id, text, text_hash, embedding)
SELECT :project, id, name, md5(name), array_fill(0.5, ARRAY[3072])::public.vector
FROM node WHERE project_id = :project AND kind = 'line_item'
""")


async def bulk_index(s: AsyncSession, pid: uuid.UUID, cid: uuid.UUID) -> int:
    """Seed the project's index in the caller's transaction; returns the hub's ID."""
    org = (await s.execute(text("SELECT id FROM org"))).scalar_one()
    base = {"org": org, "project": pid, "connection": cid}
    for kind, n, prefix, code in (
        ("symbol", SYMBOLS, "commission_", True),
        ("file", FILES, "file_", True),
        ("line_item", ITEMS, "Commission ", False),
        ("module", MODULES, "Module ", False),
    ):
        params = base | {"kind": kind, "n": n, "prefix": prefix, "code": code}
        await s.execute(_NODES, params | {"object": "big/repo"})
    hub = (
        await s.execute(
            text(
                "SELECT min(id) FROM node WHERE project_id = :p AND kind = 'symbol'"
                " AND object = 'big/repo'"
            ),
            {"p": base["project"]},
        )
    ).scalar_one()
    scoped = {"project": base["project"], "fileref": "big/repo:file/"}
    await s.execute(_EDGES, {"project": base["project"]})
    await s.execute(_CONTAINS, scoped | {"files": FILES})
    await s.execute(_HUB, {"project": base["project"], "hub": hub})
    await s.execute(_CHUNKS, {"project": base["project"]})
    for table in ("node", "edge", "chunk"):
        await s.execute(text(f"ANALYZE {table}"))
    return hub


async def row_counts(s: AsyncSession, project_id: uuid.UUID) -> dict[str, int]:
    """The project's node, edge and chunk rows, counted on each table."""
    query = "SELECT count(*) FROM {} WHERE project_id = :p"
    return {
        t: (await s.execute(text(query.format(t)), {"p": project_id})).scalar_one()
        for t in ("node", "edge", "chunk")
    }


async def set_secrets(
    s: AsyncSession, connection_id: uuid.UUID, access: str, refresh: str, password: str
) -> None:
    """Store tokens and a credentials secret on the connection, as a connect would."""
    await s.execute(
        text(
            "UPDATE connection SET access_token = :a, refresh_token = :r,"
            " secrets = :s WHERE id = :id"
        ),
        {
            "a": access,
            "r": refresh,
            "s": f'{{"password": "{password}"}}',
            "id": connection_id,
        },
    )


async def expire(s: AsyncSession, decision_id: str, at: datetime) -> None:
    await s.execute(
        update(DecisionTable)
        .where(DecisionTable.id == decision_id)
        .values(valid_until=at)
    )
