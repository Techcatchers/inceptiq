"""The Knowledge base's project routes (ADR 0017 §1-§4) against Postgres and the real
queue, with the toy re-labelled a code integration: admins only, the node page,
search and lookups, an entry and its capped neighbours, each source's health, Purge
and Re-index. No response carries a token or a secret."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.api.tests.test_sync_route import code_toy
from core.cr.tests.simulation_factory import new_contract, new_simulation
from core.db.repos import (
    connections,
    contracts,
    explorations,
    graph,
    profile,
    simulations,
)
from core.db.rows import HealthCheck, IntegrationScope, NewEdge, NewNode
from core.db.testing import Sessions
from core.db.tests.test_graph import node
from inceptiq_sdk import Resource

__all__ = ["code_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("code_toy"),
]
REPO, OLD, NEW = "acme/billing", "acme/old", "acme/new"
CALLERS = 30
SECRET_WORDS = ("token", "secret", "password")


@dataclass(frozen=True)
class Seed:
    http: AsyncClient
    ada: dict[str, str]
    pid: str
    cid: str

    @property
    def kb(self) -> str:
        return f"/api/projects/{self.pid}/kb"


def call(src: str, dst: str, *, heuristic: bool = False) -> NewEdge:
    return NewEdge(src=src, dst=dst, kind="calls", heuristic=heuristic)


def nodes() -> list[NewNode]:
    ts = node("b.ts#format").model_copy(update={"language": "typescript"})
    # Python and Postgres may lower "İ" and "É" apart: the cursor holds Postgres's
    named = [node("p.py#rate_100%"), node("p.py#rateX1000"), node("p.py#İÉclair")]
    callers = [node(f"h.py#caller{i:02d}") for i in range(CALLERS)]
    fixed = [node("a.py", kind="file"), node("a.py#calc"), ts, node("c.py#hub")]
    return [*fixed, *named, *callers]


def edges() -> list[NewEdge]:
    hub = [call(f"h.py#caller{i:02d}", "c.py#hub") for i in range(CALLERS)]
    return [call("a.py#calc", "b.ts#format", heuristic=True), *hub]


async def seed(api: Api, db: Sessions) -> Seed:
    """A code connection reading ``REPO`` (indexed at ``s1``, its status at ``s2``) and
    ``NEW`` (never synced); ``OLD`` left the scope, its entries left behind."""
    http, project = await start(api, db)
    pid, now = uuid.UUID(project), datetime.now(UTC)
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        (row,) = await connections.list_connections(s, pid)
        granted = [Resource(ref=r, name=r.title()) for r in (REPO, OLD, NEW)]
        check = HealthCheck(health="ok", detail="ok", checked_at=now, resources=granted)
        await connections.record_health(s, pid, row.id, check)
        scope = IntegrationScope(resources=[REPO, NEW])
        await connections.put_scope(s, pid, row.id, scope=scope, enabled=True)
        base = {"org_id": org.id, "project_id": pid, "connection_id": row.id}
        await graph.load(
            s, **base, system="toy", object_=REPO, sha="s1", observed_at=now,
            nodes=nodes(), edges=edges(),
        )  # fmt: skip
        await graph.load(
            s, **base, system="toy", object_=OLD, sha="o1", observed_at=now,
            nodes=[node("x.py#gone"), node("x.py#left")],
            edges=[call("x.py#gone", "x.py#left")],
        )  # fmt: skip
        status: dict[str, JsonValue] = {
            "status": "ok",
            "sha": "s2",
            "indexer": "codegraph@1",
            "finished_at": now.isoformat(),
            "seconds": 4.2,
        }
        await connections.set_sync(s, pid, row.id, REPO, status)
        await s.commit()
    ada = await sign_in(http, "ada")
    return Seed(http, ada, project, str(row.id))


def keys(value: object) -> set[str]:
    if isinstance(value, dict):
        found = cast("dict[str, object]", value)
        return set(found) | {k for v in found.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for v in cast("list[object]", value) for k in keys(v)}
    return set()


def no_secrets(body: object) -> None:
    leaked = {k for k in keys(body) if any(w in k.lower() for w in SECRET_WORDS)}
    assert not leaked, leaked


async def node_id(s: Seed, ref: str) -> int:
    got = await s.http.get(f"{s.kb}/nodes", params={"ref": ref}, headers=s.ada)
    (only,) = got.json()["items"]
    return only["id"]


async def test_only_admins_reach_it(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    hub = await node_id(s, f"{REPO}:c.py#hub")
    gets = [
        f"{s.kb}/sources",
        f"{s.kb}/nodes",
        f"{s.kb}/nodes/{hub}",
        f"{s.kb}/nodes/{hub}/neighbours",
        f"{s.kb}/contracts",
        "/api/kb/decisions",
        "/api/kb/decisions/D-0142",
    ]
    purge = f"/api/projects/{s.pid}/connections/{s.cid}/purge"
    retire = "/api/kb/decisions/D-0142/retire"
    for user in ("sofia", "val"):
        who = await sign_in(s.http, user)
        for url in gets:
            assert (await s.http.get(url, headers=who)).status_code == 403, url
        assert (await s.http.post(purge, headers=who)).status_code == 403
        body = {"reason": "old"}
        assert (await s.http.post(retire, json=body, headers=who)).status_code == 403
    sofia = await sign_in(s.http, "sofia")
    sync = f"/api/projects/{s.pid}/connections/{s.cid}/sync"
    refused = await s.http.post(sync, json={"reindex": True}, headers=sofia)
    assert refused.status_code == 403  # Sync now itself stays open to editors


async def test_pages_neither_repeat_nor_skip_and_search_is_literal(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    seen: list[dict[str, object]] = []
    params: dict[str, str | int] = {
        "kind": "symbol",
        "limit": 1,
    }  # every row ends a page
    while True:
        page = (await s.http.get(f"{s.kb}/nodes", params=params, headers=s.ada)).json()
        no_secrets(page)
        seen += page["items"]
        if page["next_cursor"] is None:
            break
        params["cursor"] = page["next_cursor"]
    assert page["total"] == len(seen) == len(nodes()) + 1  # OLD has 2; a file is none
    assert len({n["id"] for n in seen}) == len(seen)
    names = [str(n["name"]).lower() for n in seen]
    assert names == sorted(names)

    async def search(q: str) -> list[str]:
        got = await s.http.get(f"{s.kb}/nodes", params={"q": q}, headers=s.ada)
        return [n["name"] for n in got.json()["items"]]

    assert await search("e_1") == ["rate_100%"]  # "_" is no wildcard
    assert await search("0%") == ["rate_100%"]  # nor is "%"
    assert set(await search("RATE")) == {"rate_100%", "rateX1000"}
    linked = {"linked_to": await node_id(s, f"{REPO}:c.py#hub"), "edge": "calls"}
    callers = await s.http.get(
        f"{s.kb}/nodes", params=linked | {"direction": "in"}, headers=s.ada
    )
    assert callers.json()["total"] == CALLERS
    bad = [
        {"q": "r"},
        {"q": "ca\x00lc"},  # Postgres text can't hold a NUL: a 422, never a 500
        {"kind": "nope"},
        {"cursor": "not-a-cursor"},
        {"cursor": "WzFd"},  # base64url JSON, but not this list's key
        linked,  # no direction
        {"linked_to": 1, "edge": "loves", "direction": "in"},
        {"limit": 201},
    ]
    for query in bad:
        got = await s.http.get(f"{s.kb}/nodes", params=query, headers=s.ada)
        assert got.status_code == 422, query


async def test_an_entry_and_its_capped_neighbours(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    calc = await node_id(s, f"{REPO}:a.py#calc")
    entry = (await s.http.get(f"{s.kb}/nodes/{calc}", headers=s.ada)).json()
    no_secrets(entry)
    assert entry["links"] == [
        {"direction": "out", "kind": "calls", "total": 1, "heuristic": 1}
    ]
    assert entry["findings"] == [
        {"kind": "name_only", "direction": "out", "count": 1, "of": 1},
        {"kind": "cross_language", "direction": "out", "count": 1, "of": 1},
    ]
    assert entry["source"]["version"] == "s1"
    assert entry["source"]["lines"] == [1, 9]
    assert entry["chunk"] is None
    assert entry["used_in"] == {"contracts": [], "explorations": []}
    gone = await s.http.get(f"{s.kb}/nodes/999999999", headers=s.ada)
    assert gone.status_code == 404
    assert gone.json()["detail"] == "This entry is gone since the last sync"

    hub = await node_id(s, f"{REPO}:c.py#hub")
    near = (await s.http.get(f"{s.kb}/nodes/{hub}/neighbours", headers=s.ada)).json()
    (group,) = near["groups"]
    assert (group["direction"], group["kind"], group["total"]) == ("in", "calls", 30)
    assert [n["name"] for n in group["nodes"]] == [f"caller{i:02d}" for i in range(12)]
    few = await s.http.get(
        f"{s.kb}/nodes/{hub}/neighbours", params={"per_group": 3}, headers=s.ada
    )
    assert len(few.json()["groups"][0]["nodes"]) == 3
    over = await s.http.get(
        f"{s.kb}/nodes/{hub}/neighbours", params={"per_group": 51}, headers=s.ada
    )
    assert over.status_code == 422


async def test_sources_show_health_drift_checks_and_stale_entries(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    got = await s.http.get(f"{s.kb}/sources", headers=s.ada)
    assert got.status_code == 200, got.text
    body = got.json()
    no_secrets(body)
    symbols = len(nodes()) - 1
    assert body["totals"] == {
        "nodes": {"file": 1, "symbol": symbols + 2},
        "edges": {"calls": CALLERS + 2},
        "chunks": 0,
        "decisions": 0,
        "contracts": 0,
    }
    (source,) = body["sources"]
    repo, new = source["resources"]
    assert (repo["ref"], repo["kind"], repo["status"], repo["version"]) == (
        REPO,
        "repo",
        "ok",
        "s2",
    )
    assert repo["drift"] is True  # its entries are at s1
    assert repo["versions"] == [{"version": "s1", "nodes": symbols + 1}]
    assert repo["checks"] == {
        "indexer": "codegraph@1",
        "name_only": 1,
        "cross_language": 1,
        "refs": None,
        "embedded": None,
    }
    assert repo["embeddings"] is None
    # never synced, and so told apart from drift
    assert (new["status"], new["synced_at"], new["drift"]) == (None, None, False)
    assert source["stale"] == [
        {
            "object": OLD,
            "why": "out_of_scope",
            "nodes": 2,
            "edges": 1,
            "chunks": 0,
            "read_at": source["stale"][0]["read_at"],
        }
    ]


async def test_used_in_names_the_contracts_and_explorations(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    calc = f"{REPO}:a.py#calc"
    org_id, cr_id = await _cr(db, s.pid)
    touched = {
        "id": "code",
        "label": "Billing code",
        "kind": "code",
        "source": "code@s1",
        "roles": ["change_target"],
        "touched": [{"ref": calc, "kind": "function"}],
        "change_kinds": [],
        "assertions": [],
        "assertion_count": 0,
    }
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        built = new_contract(sim.id).model_copy(update={"systems": [touched]})
        await contracts.create_version(session, org_id, cr_id, built)
        run = await explorations.start(session, org_id, cr_id)
        impact: list[JsonValue] = [
            {"connection_id": s.cid, "impact": {"symbols": [{"ref": calc}]}}
        ]
        await explorations.update_exploration(session, run.id, impact=impact)
        await explorations.finish(session, run.id, outcome="ok")
        await session.commit()
    entry = await s.http.get(f"{s.kb}/nodes/{await node_id(s, calc)}", headers=s.ada)
    assert entry.json()["used_in"] == {
        "contracts": [
            {
                "cr": cr_id,
                "version": 1,
                "status": "in_sign_off",
                "system": "Billing code",
            }
        ],
        "explorations": [{"cr": cr_id, "title": "Pay 8%"}],
    }
    hub = await s.http.get(
        f"{s.kb}/nodes/{await node_id(s, f'{REPO}:c.py#hub')}", headers=s.ada
    )
    assert hub.json()["used_in"] == {"contracts": [], "explorations": []}
    listed = (await s.http.get(f"{s.kb}/contracts", headers=s.ada)).json()
    (row,) = listed["items"]
    assert (row["cr"], row["version"], row["title"], row["decisions"]) == (
        cr_id,
        1,
        "Pay 8%",
        1,
    )
    assert row["systems"] == [
        {
            "id": "code",
            "label": "Billing code",
            "roles": ["change_target"],
            "refs": [calc],
        }
    ]
    assert (row["scenarios"], listed["total"], listed["next_cursor"]) == (2, 1, None)
    none = await s.http.get(f"{s.kb}/contracts", params={"q": "zz"}, headers=s.ada)
    assert none.json()["total"] == 0
