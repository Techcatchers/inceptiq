"""QA's Knowledge base cases (ADR 0017 §1-§4) on test_kb_api's seed, against Postgres:
another project's IDs answer 404, no stored token or secret value reaches a response,
search and filters, pages that neither repeat nor skip across a large non-ASCII set or
while a sync reloads the repo, neighbours capped per group with true totals, Purge of an
access-removed repo, and Re-index making an unchanged commit load again."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import JsonValue

from core import index_store, indexer
from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in
from core.api.tests.test_kb_api import (
    NEW,
    OLD,
    REPO,
    Seed,
    call,
    edges,
    node_id,
    nodes,
    seed,
)
from core.api.tests.test_sync_route import code_toy
from core.db.repos import connections, graph, profile
from core.db.rows import HealthCheck, NewEdge, NewNode
from core.db.testing import Sessions, connect, graph_rows
from core.db.tests.kb_seed import set_secrets
from core.db.tests.test_graph import node
from core.integrations import repo_sync, sync_queue
from inceptiq_sdk import Resource

__all__ = ["code_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("code_toy"),
]
SECRETS = ("tok-QA-access-7f3a", "tok-QA-refresh-91bc", "pw-QA-secret-55de")
ODD = ("é", "E", "e", "Ω", "ß", "İ", "a_", "A%", "z", "Z", "ø", "日本")


async def _load(
    s: Seed, db: Sessions, extra: list[NewNode], more: list[NewEdge]
) -> None:
    """Reload ``REPO`` (a sync) with the seed's entries plus ``extra``: IDs survive."""
    pid = uuid.UUID(s.pid)
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        await graph.load(
            session, org_id=org.id, project_id=pid, connection_id=uuid.UUID(s.cid),
            system="toy", object_=REPO, sha="s3",
            observed_at=datetime.now(UTC) + timedelta(seconds=len(extra) + 1),
            nodes=[*nodes(), *extra], edges=[*edges(), *more],
        )  # fmt: skip
        await session.commit()


async def _page_all(s: Seed, params: dict[str, str | int]) -> tuple[list[int], int]:
    ids: list[int] = []
    while True:
        got = await s.http.get(f"{s.kb}/nodes", params=params, headers=s.ada)
        assert got.status_code == 200, got.text
        page = got.json()
        ids += [n["id"] for n in page["items"]]
        if page["next_cursor"] is None:
            return ids, page["total"]
        params = params | {"cursor": page["next_cursor"]}


async def test_another_projects_ids_answer_404(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    made = await s.http.post("/api/projects", json={"name": "Other"}, headers=s.ada)
    other = made.json()["id"]
    hub = await node_id(s, f"{REPO}:c.py#hub")
    async with db() as session:
        row = await connect(session, uuid.UUID(other))
        await session.commit()
    base = f"/api/projects/{other}/kb"
    for url in (f"{base}/nodes/{hub}", f"{base}/nodes/{hub}/neighbours"):
        assert (await s.http.get(url, headers=s.ada)).status_code == 404, url
    linked = {"linked_to": hub, "edge": "calls", "direction": "in"}
    got = await s.http.get(f"{base}/nodes", params=linked, headers=s.ada)
    assert got.status_code == 404
    listed = await s.http.get(f"{base}/nodes", headers=s.ada)
    assert listed.json()["total"] == 0
    cross = f"/api/projects/{s.pid}/connections/{row.id}/purge"
    assert (await s.http.post(cross, headers=s.ada)).status_code == 404
    val = await sign_in(s.http, "val")
    sync = f"/api/projects/{s.pid}/connections/{s.cid}/sync"
    refused = await s.http.post(sync, json={"reindex": True}, headers=val)
    assert refused.status_code == 403
    gone = await s.http.get(f"{s.kb}/sources", headers=val)
    assert gone.json()["detail"] == "Forbidden: admin only"


async def test_no_stored_secret_value_reaches_a_response(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    async with db() as session:
        await set_secrets(session, uuid.UUID(s.cid), *SECRETS)
        await session.commit()
    hub = await node_id(s, f"{REPO}:c.py#hub")
    urls = [
        f"{s.kb}/sources",
        f"{s.kb}/nodes",
        f"{s.kb}/nodes?q=hub",
        f"{s.kb}/nodes/{hub}",
        f"{s.kb}/nodes/{hub}/neighbours",
        f"{s.kb}/contracts",
        "/api/kb/decisions",
    ]
    for url in urls:
        got = await s.http.get(url, headers=s.ada)
        assert got.status_code == 200, (url, got.text)
        for value in SECRETS:
            assert value not in got.text, url
        for word in ('"embedding"', "access_token", "refresh_token", '"body"'):
            assert word not in got.text, (url, word)


async def test_search_filters_and_their_refusals(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    await _load(s, db, [node("q.py#back\\slash"), node("q.py#backXslash")], [])

    async def names(**params: str | int) -> list[str]:
        got = await s.http.get(f"{s.kb}/nodes", params=params, headers=s.ada)
        assert got.status_code == 200, (params, got.text)
        return [n["name"] for n in got.json()["items"]]

    assert await names(q="k\\s") == ["back\\slash"]  # the escape itself is literal
    assert await names(q="q.py#back") == ["back\\slash", "backXslash"]  # a ref
    assert await names(kind="file") == ["a.py"]
    assert len(await names(connection_id=s.cid, limit=200)) == len(nodes()) + 4
    assert await names(connection_id=str(uuid.uuid4())) == []
    calc = await node_id(s, f"{REPO}:a.py#calc")
    assert await names(linked_to=calc, edge="calls", direction="out") == ["format"]
    assert await names(linked_to=calc, edge="calls", direction="in") == []
    bad: list[dict[str, str | int]] = [
        {"limit": 0},
        {"q": "x" * 201},
        {"connection_id": "not-a-uuid"},
        {"linked_to": calc, "edge": "calls", "direction": "sideways"},
        {"linked_to": calc, "edge": "calls"},
        {"edge": "calls"},
    ]
    for query in bad:
        got = await s.http.get(f"{s.kb}/nodes", params=query, headers=s.ada)
        assert got.status_code == 422, query
    unknown = {"linked_to": 999999999, "edge": "calls", "direction": "in"}
    got = await s.http.get(f"{s.kb}/nodes", params=unknown, headers=s.ada)
    assert got.status_code == 404
    near = f"{s.kb}/nodes/{calc}/neighbours"
    assert (
        await s.http.get(near, params={"per_group": 0}, headers=s.ada)
    ).status_code == 422


async def test_a_large_non_ascii_set_pages_without_repeat_or_skip(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    big = [node(f"big.py#{ODD[i % len(ODD)]}{i % 7}x{i}") for i in range(450)]
    big += [node(f"big.py~{i}#Same") for i in range(20)]  # ties go by ID
    await _load(s, db, big, [])
    async with db() as session:
        expected = await graph_rows(session, "node", uuid.UUID(s.pid))
    for limit in (37, 200):
        ids, total = await _page_all(s, {"limit": limit})
        assert total == expected == len(ids)
        assert len(set(ids)) == len(ids), limit


async def test_pages_neither_repeat_nor_skip_while_a_sync_reloads(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    before, _ = await _page_all(s, {"kind": "symbol", "limit": 200})
    first = await s.http.get(
        f"{s.kb}/nodes", params={"kind": "symbol", "limit": 5}, headers=s.ada
    )
    seen = [n["id"] for n in first.json()["items"]]
    # A sync lands mid-browse: the same entries, re-stamped, plus new ones either side.
    await _load(s, db, [node("n.py#aaa_new"), node("n.py#zzz_new")], [])
    rest, _ = await _page_all(
        s, {"kind": "symbol", "limit": 5, "cursor": first.json()["next_cursor"]}
    )
    seen += rest
    assert len(set(seen)) == len(seen)  # no repeat
    assert set(before) <= set(seen)  # no entry that lasted the sync is skipped


async def test_neighbours_cap_every_group_and_keep_its_total(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    outs = [node(f"o.py#callee{i:02d}") for i in range(15)]
    more = [call("c.py#hub", f"o.py#callee{i:02d}", heuristic=i < 4) for i in range(15)]
    more.append(NewEdge(src="c.py", dst="c.py#hub", kind="contains", heuristic=False))
    await _load(s, db, [*outs, node("c.py", kind="file")], more)
    hub = await node_id(s, f"{REPO}:c.py#hub")
    url = f"{s.kb}/nodes/{hub}/neighbours"
    got = await s.http.get(url, params={"per_group": 5}, headers=s.ada)
    groups = {(g["direction"], g["kind"]): g for g in got.json()["groups"]}
    assert {k: g["total"] for k, g in groups.items()} == {
        ("in", "calls"): 30,
        ("in", "contains"): 1,
        ("out", "calls"): 15,
    }
    assert [len(g["nodes"]) for g in groups.values()] == [5, 1, 5]
    out = [n["name"] for n in groups["out", "calls"]["nodes"]]
    assert out == [f"callee{i:02d}" for i in range(5)]
    assert [n["heuristic"] for n in groups["out", "calls"]["nodes"]] == [True] * 4 + [
        False
    ]
    entry = (await s.http.get(f"{s.kb}/nodes/{hub}", headers=s.ada)).json()
    assert {(k["direction"], k["kind"]): k["total"] for k in entry["links"]} == {
        k: g["total"] for k, g in groups.items()
    }


async def test_purge_takes_an_access_removed_repo_and_queues_only_the_out_of_scope_clone(
    api: Api, db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await seed(api, db)
    pid, cid = uuid.UUID(s.pid), uuid.UUID(s.cid)
    queued: list[str | None] = []

    async def enqueue_purge(
        _o: uuid.UUID, _p: uuid.UUID, _c: uuid.UUID, ref: str | None = None
    ) -> None:
        queued.append(ref)

    monkeypatch.setattr(sync_queue, "enqueue_purge", enqueue_purge)
    async with db() as session:
        now = datetime.now(UTC)
        granted = [Resource(ref=r, name=r) for r in (OLD, NEW)]  # REPO's access went
        check = HealthCheck(health="ok", detail="ok", checked_at=now, resources=granted)
        await connections.record_health(session, pid, cid, check)
        await session.commit()
    body = (await s.http.get(f"{s.kb}/sources", headers=s.ada)).json()
    assert {(x["object"], x["why"]) for x in body["sources"][0]["stale"]} == {
        (REPO, "unreadable"),
        (OLD, "out_of_scope"),
    }
    url = f"/api/projects/{s.pid}/connections/{s.cid}/purge"
    done = (await s.http.post(url, headers=s.ada)).json()
    assert sorted(done["objects"]) == sorted([REPO, OLD])
    assert done["nodes"] == len(nodes()) + 2
    assert queued == [OLD]  # a clone still in scope stays
    async with db() as session:
        for table in ("node", "edge", "chunk"):
            assert await graph_rows(session, table, pid) == 0, table
        row = await connections.get_connection(session, pid, cid)
    assert row is not None
    resources = row.sync["resources"]
    assert isinstance(resources, dict)
    status = resources[REPO]
    assert isinstance(status, dict)
    assert (status.get("sha"), status.get("indexer")) == (None, None)
    assert row.scope.resources == [REPO, NEW]


async def test_a_failed_code_sync_is_never_stale_and_purge_keeps_it(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    pid = uuid.UUID(s.pid)
    async with db() as session:
        failed: dict[str, JsonValue] = {"status": "failed", "error": "git timed out"}
        await connections.set_sync(session, pid, uuid.UUID(s.cid), REPO, failed)
        before = await graph_rows(session, "node", pid)
        await session.commit()
    url = f"/api/projects/{s.pid}/connections/{s.cid}/purge"
    kept = await s.http.post(url, json={"objects": [REPO]}, headers=s.ada)
    assert kept.status_code == 422
    async with db() as session:
        assert await graph_rows(session, "node", pid) == before


async def test_reindex_makes_an_unchanged_commit_load_again(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    pid, cid = uuid.UUID(s.pid), uuid.UUID(s.cid)
    sha = "2" * 40
    built = index_store.build_path(s.pid, s.cid, REPO)
    built.write_bytes(b"")
    good: dict[str, JsonValue] = {
        "status": "ok",
        "sha": sha,
        "indexer": indexer.INDEXER,
    }
    async with db() as session:
        await connections.set_sync(session, pid, cid, REPO, good)
        await session.commit()
        held = await connections.get_connection(session, pid, cid)
    assert held is not None
    await index_store.store(built, str(held.org_id), s.pid, s.cid, REPO, sha)  # stored
    assert await repo_sync.unchanged(
        good, sha, held, REPO
    )  # a plain sync would skip it
    sync = f"/api/projects/{s.pid}/connections/{s.cid}/sync"
    got = await s.http.post(sync, json={"refs": [REPO], "reindex": True}, headers=s.ada)
    assert got.status_code == 202, got.text
    async with db() as session:
        row = await connections.get_connection(session, pid, cid)
    assert row is not None
    resources = row.sync["resources"]
    assert isinstance(resources, dict)
    assert not await repo_sync.unchanged(resources[REPO], sha, row, REPO)
