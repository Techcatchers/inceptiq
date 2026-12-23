"""The Knowledge base's maintenance actions (ADR 0017 §4) against Postgres and the real
queue, with the toy re-labelled a code integration: Purge removes only stale entries
(counted on the tables) and twice is zeros, an unread grant makes nothing stale, and
Re-index clears the stored version, a queued ref's too."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_kb_api import NEW, OLD, REPO, nodes, seed
from core.api.tests.test_sync_route import code_toy
from core.db.repos import connections, graph, profile
from core.db.rows import IntegrationScope
from core.db.testing import Sessions, graph_rows
from core.db.tests.test_graph import node
from core.logging import captured

__all__ = ["code_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("code_toy"),
]


async def test_purge_removes_only_stale_entries_and_twice_is_zeros(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    pid = uuid.UUID(s.pid)
    url = f"/api/projects/{s.pid}/connections/{s.cid}/purge"
    kept = await s.http.post(url, json={"objects": [REPO]}, headers=s.ada)
    assert kept.status_code == 422  # in scope and readable
    async with db() as session:
        before = await graph_rows(session, "edge", pid)
    with captured() as lines:
        done = await s.http.post(url, json={"objects": [OLD]}, headers=s.ada)
    assert done.json() == {"objects": [OLD], "nodes": 2, "edges": 1, "chunks": 0}
    async with db() as session:
        assert await graph_rows(session, "edge", pid) == before - 1  # really gone
        assert await graph_rows(session, "node", pid) == len(nodes())
    (line,) = [x for x in lines if x["event"] == "kb.purged"]
    assert line["attrs"] == {"objects": 1, "nodes": 2, "edges": 1, "chunks": 0}
    assert OLD not in str(lines)  # counts only, never a ref
    after = (await s.http.get(f"{s.kb}/sources", headers=s.ada)).json()
    assert after["sources"][0]["stale"] == []
    assert after["totals"]["nodes"]["symbol"] == len(nodes()) - 1
    zeros: dict[str, object] = {"objects": [], "nodes": 0, "edges": 0, "chunks": 0}
    assert (await s.http.post(url, json={}, headers=s.ada)).json() == zeros
    same = await s.http.post(url, json={"objects": [OLD]}, headers=s.ada)
    assert (same.status_code, same.json()) == (200, zeros)  # a repeat, as it was
    row = (await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)).json()
    assert row[0]["scope"]["resources"] == [REPO, NEW]  # the scope never changes


async def test_an_unread_grant_makes_nothing_stale(api: Api, db: Sessions) -> None:
    """A connection whose grant was never read (``resources`` null) can't say what is
    missing or out of scope, so Purge finds nothing."""
    http, project = await start(api, db)
    pid, now = uuid.UUID(project), datetime.now(UTC)
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        (row,) = await connections.list_connections(s, pid)
        scope = IntegrationScope(resources=[REPO])
        await connections.put_scope(s, pid, row.id, scope=scope, enabled=True)
        await graph.load(
            s, org_id=org.id, project_id=pid, connection_id=row.id, system="toy",
            object_=OLD, sha="o1", observed_at=now, nodes=[node("x.py#gone")], edges=[],
        )  # fmt: skip
        await s.commit()
    ada = await sign_in(http, "ada")
    body = (await http.get(f"/api/projects/{project}/kb/sources", headers=ada)).json()
    assert body["sources"][0]["stale"] == []
    purge = f"/api/projects/{project}/connections/{row.id}/purge"
    assert (await http.post(purge, headers=ada)).json()["nodes"] == 0


async def test_reindex_clears_a_queued_ref_too_and_skips_a_running_one(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    pid, cid = uuid.UUID(s.pid), uuid.UUID(s.cid)
    async with db() as session:
        queued: dict[str, JsonValue] = {"status": "queued"}  # keeps its sha, s2
        await connections.set_sync(session, pid, cid, REPO, queued)
        await connections.set_sync(session, pid, cid, NEW, {"status": "running"})
        await session.commit()
    sync = f"/api/projects/{s.pid}/connections/{s.cid}/sync"
    with captured() as lines:
        got = await s.http.post(sync, json={"reindex": True}, headers=s.ada)
    assert got.status_code == 202, got.text
    (line,) = [x for x in lines if x["event"] == "kb.reindex_queued"]
    assert line["attrs"] == {"refs": 1}  # NEW is running: left to finish
    after = (await s.http.get(f"{s.kb}/sources", headers=s.ada)).json()
    repo, new = after["sources"][0]["resources"]
    assert (repo["status"], repo["version"]) == ("queued", None)
    assert new["status"] == "running"


async def test_reindex_clears_the_stored_version_for_admins(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    sync = f"/api/projects/{s.pid}/connections/{s.cid}/sync"
    with captured() as lines:
        got = await s.http.post(
            sync, json={"refs": [REPO], "reindex": True}, headers=s.ada
        )
    assert got.status_code == 202, got.text
    (line,) = [x for x in lines if x["event"] == "kb.reindex_queued"]
    assert line["attrs"] == {"refs": 1}
    after = (await s.http.get(f"{s.kb}/sources", headers=s.ada)).json()
    repo = after["sources"][0]["resources"][0]
    assert (repo["status"], repo["version"], repo["checks"]["indexer"]) == (
        "queued",
        None,
        None,
    )
