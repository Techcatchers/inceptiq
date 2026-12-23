"""QA's Knowledge base cases on a planning source (ADR 0017 §2, §4), on test_kb_planning's
seed: a line item's entry carries its embedded text but never the vector, and Purge
after a transient failure deletes nothing."""

import uuid
from typing import cast

import pytest
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in
from core.api.tests.test_kb_planning import MODEL, VECTOR, seed
from core.api.tests.test_sync_route import planning_toy
from core.db.repos import connections
from core.db.testing import Sessions, graph_rows

__all__ = ["planning_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("planning_toy"),
]
TRANSIENT = ("rate_limited", "timed_out", "needs_reconnect", "upstream", "model_locked")


def _floats(value: object) -> int:
    """The longest list of floats anywhere in a response."""
    if isinstance(value, dict):
        found = cast("dict[str, object]", value)
        return max((_floats(v) for v in found.values()), default=0)
    if isinstance(value, list):
        items = cast("list[object]", value)
        own = len(items) if items and all(isinstance(v, float) for v in items) else 0
        return max([own, *(_floats(v) for v in items)])
    return 0


async def test_an_entry_sends_its_chunk_text_never_the_vector(
    api: Api, db: Sessions
) -> None:
    http, project, _ = await seed(api, db)
    ada = await sign_in(http, "ada")
    kb = f"/api/projects/{project}/kb"
    ref = f"{MODEL}:line_item/i1"
    (item,) = (await http.get(f"{kb}/nodes", params={"ref": ref}, headers=ada)).json()[
        "items"
    ]
    got = await http.get(f"{kb}/nodes/{item['id']}", headers=ada)
    entry = got.json()
    assert entry["chunk"]["text"] == "today"
    assert entry["chunk"]["stale"] is False
    assert _floats(entry) < len(VECTOR)
    assert '"embedding"' not in got.text
    near = await http.get(f"{kb}/nodes/{item['id']}/neighbours", headers=ada)
    assert _floats(near.json()) == 0


@pytest.mark.parametrize("reason", TRANSIENT)
async def test_purge_after_a_transient_failure_deletes_nothing(
    api: Api, db: Sessions, reason: str
) -> None:
    http, project, cid = await seed(api, db)
    pid = uuid.UUID(project)
    async with db() as s:
        failed: dict[str, JsonValue] = {"status": "failed", "reason": reason}
        await connections.set_sync(s, pid, uuid.UUID(cid), MODEL, failed)
        await s.commit()
        before = {t: await graph_rows(s, t, pid) for t in ("node", "edge", "chunk")}
    ada = await sign_in(http, "ada")
    url = f"/api/projects/{project}/connections/{cid}/purge"
    zeros: dict[str, object] = {"objects": [], "nodes": 0, "edges": 0, "chunks": 0}
    assert (await http.post(url, headers=ada)).json() == zeros
    named = await http.post(url, json={"objects": [MODEL]}, headers=ada)
    assert named.status_code == 422  # held entries that aren't stale
    async with db() as s:
        after = {t: await graph_rows(s, t, pid) for t in ("node", "edge", "chunk")}
    assert after == before
