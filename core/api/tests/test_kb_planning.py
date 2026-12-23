"""The Knowledge base on a planning source (ADR 0017 §3, §4), with the toy re-labelled
a planning integration: embedding coverage (current, stale and missing chunks), the
formula-reference checks, an unreadable model's stale entries, and Purge clearing its
stored version so the next good sync loads it whole."""

import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core import llm
from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_sync_route import planning_toy
from core.db.repos import connections, plan, profile
from core.db.rows import HealthCheck, IntegrationScope
from core.db.testing import Sessions, graph_rows
from core.tests.planning import ITEMS, batch
from inceptiq_sdk import Resource

__all__ = ["planning_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("planning_toy"),
]
MODEL = "w1/m1"
REFS: dict[str, JsonValue] = {
    "matched": 5,
    "api_only": 1,
    "tokenizer_only": 0,
    "unresolved": 1,
}
VECTOR = [0.5] * 3072


async def seed(api: Api, db: Sessions) -> tuple[AsyncClient, str, str]:
    """The model loaded at ``v1``: line item i1 embedded from today's text, i2 from an
    old one, the other five not embedded."""
    http, project = await start(api, db)
    pid, now = uuid.UUID(project), datetime.now(UTC)
    exported = batch(MODEL, "v1")
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        (row,) = await connections.list_connections(s, pid)
        granted = [Resource(ref=MODEL, name="Comp Model")]
        check = HealthCheck(health="ok", detail="ok", checked_at=now, resources=granted)
        await connections.record_health(s, pid, row.id, check)
        scope = IntegrationScope(resources=[MODEL])
        await connections.put_scope(s, pid, row.id, scope=scope, enabled=True)
        await plan.load_batch(
            s,
            org_id=org.id,
            project_id=pid,
            connection_id=row.id,
            system="toy",
            object_=MODEL,
            batch=exported,
            observed_at=now,
        )
        items = {n.ref: n for n in exported.nodes if n.kind == "line_item"}
        first, second = f"{MODEL}:line_item/i1", f"{MODEL}:line_item/i2"
        current = plan.expected_hash(
            items[first].name, items[first].attrs, llm.embed_identity()
        )
        chunks = [(first, "today", current, VECTOR), (second, "old", "0" * 64, VECTOR)]
        await plan.put_chunks(s, pid, "toy", chunks)
        status: dict[str, JsonValue] = {
            "status": "ok",
            "sha": "v1",
            "indexer": "plan@1",
            "refs": REFS,
            "embedded": 2,
        }
        await connections.set_sync(s, pid, row.id, MODEL, status)
        await s.commit()
    return http, project, str(row.id)


async def test_a_planning_source_shows_its_embeddings_and_checks(
    api: Api, db: Sessions
) -> None:
    http, project, _ = await seed(api, db)
    ada = await sign_in(http, "ada")
    body = (await http.get(f"/api/projects/{project}/kb/sources", headers=ada)).json()
    (model,) = body["sources"][0]["resources"]
    assert (model["kind"], model["version"], model["drift"]) == ("model", "v1", False)
    assert model["embeddings"] == {
        "embeddable": len(ITEMS),
        "embedded": 2,
        "stale": 1,
    }
    assert model["checks"] == {
        "indexer": "plan@1",
        "name_only": None,
        "cross_language": None,
        "refs": REFS,
        "embedded": 2,
    }
    assert body["sources"][0]["stale"] == []
    assert body["totals"]["chunks"] == 2


async def test_an_unreadable_model_is_stale_and_purge_clears_its_version(
    api: Api, db: Sessions
) -> None:
    http, project, cid = await seed(api, db)
    async with db() as s:
        failed: dict[str, JsonValue] = {
            "status": "failed",
            "reason": "model_not_open",
            "error": "your login can see this model but can't open it",
        }
        await connections.set_sync(s, uuid.UUID(project), uuid.UUID(cid), MODEL, failed)
        await s.commit()
    ada = await sign_in(http, "ada")
    sources = f"/api/projects/{project}/kb/sources"
    (stale,) = (await http.get(sources, headers=ada)).json()["sources"][0]["stale"]
    entries = 1 + 3 + len(ITEMS)  # the model, its modules and its line items
    assert (stale["object"], stale["why"], stale["nodes"], stale["chunks"]) == (
        MODEL,
        "unreadable",
        entries,
        2,
    )
    url = f"/api/projects/{project}/connections/{cid}/purge"
    done = (await http.post(url, json={"objects": [MODEL]}, headers=ada)).json()
    assert (done["nodes"], done["chunks"]) == (entries, 2)
    async with db() as s:  # really gone, counted on the tables
        for table in ("node", "edge", "chunk"):
            assert await graph_rows(s, table, uuid.UUID(project)) == 0, table
    (model,) = (await http.get(sources, headers=ada)).json()["sources"][0]["resources"]
    assert (model["version"], model["checks"]["indexer"], model["nodes"]) == (
        None,
        None,
        {},
    )
    assert model["reason"] == "model_not_open"  # the stored reason stays as it was


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("failed", "rate_limited"),
        ("failed", "timed_out"),
        ("failed", "needs_reconnect"),
        ("failed", "upstream"),
        ("failed", "model_locked"),
        ("ok", "model_not_open"),  # a stale code on a good sync
        ("queued", "model_not_open"),  # a retry on its way
    ],
)
async def test_a_transient_failure_or_a_retry_is_never_stale(
    api: Api, db: Sessions, status: str, reason: str
) -> None:
    http, project, cid = await seed(api, db)
    async with db() as s:
        patch: dict[str, JsonValue] = {"status": status, "reason": reason}
        await connections.set_sync(s, uuid.UUID(project), uuid.UUID(cid), MODEL, patch)
        await s.commit()
    ada = await sign_in(http, "ada")
    body = (await http.get(f"/api/projects/{project}/kb/sources", headers=ada)).json()
    assert body["sources"][0]["stale"] == []


async def test_a_line_item_whose_attrs_dont_parse_never_takes_the_page_down(
    api: Api, db: Sessions
) -> None:
    """One stored row with attrs a line item can't have (no module or format, as QA
    seeded) counts as a stale embedding, and its entry shows its chunk unchecked."""
    http, project, cid = await seed(api, db)
    pid, now = uuid.UUID(project), datetime.now(UTC)
    exported = batch(MODEL, "v2")
    model = next(n for n in exported.nodes if n.ref == MODEL)
    bad = model.model_copy(
        update={
            "kind": "line_item",
            "ref": f"{MODEL}:line_item/odd",
            "name": "Odd",
            "attrs": {"formula": "SUM(x1)"},
        }
    )
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        loaded = exported.model_copy(update={"nodes": [*exported.nodes, bad]})
        await plan.load_batch(
            s,
            org_id=org.id,
            project_id=pid,
            connection_id=uuid.UUID(cid),
            system="toy",
            object_=MODEL,
            batch=loaded,
            observed_at=now,
        )
        await plan.put_chunks(s, pid, "toy", [(bad.ref, "odd", "0" * 64, VECTOR)])
        await s.commit()
    ada = await sign_in(http, "ada")
    got = await http.get(f"/api/projects/{project}/kb/sources", headers=ada)
    assert got.status_code == 200, got.text
    (resource,) = got.json()["sources"][0]["resources"]
    # i1 is current, i2 old, the odd one can't be checked: two stale of three
    assert resource["embeddings"] == {
        "embeddable": len(ITEMS) + 1,
        "embedded": 3,
        "stale": 2,
    }
    found = await http.get(
        f"/api/projects/{project}/kb/nodes", params={"ref": bad.ref}, headers=ada
    )
    (item,) = found.json()["items"]
    entry = await http.get(
        f"/api/projects/{project}/kb/nodes/{item['id']}", headers=ada
    )
    assert entry.status_code == 200, entry.text
    assert entry.json()["chunk"]["text"] == "odd"
    assert entry.json()["chunk"]["stale"] is None
