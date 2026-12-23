"""Sync now, and the scope's and disconnect's sync hooks (ADR 0005 §5, ADR 0006 §5),
against Postgres and the real queue, with the toy re-labelled a code or a planning
integration. No worker
runs: these check what is queued, not the sync itself (``test_sync.py``)."""

import json
import uuid
from pathlib import Path
from typing import cast

import pytest

from core import queue
from core.api.auth.tests.support import USERS, settings
from core.api.integrations import SyncOut
from core.api.main import create_app
from core.api.tests.conftest import Api, bearer
from core.api.tests.test_connections import Setup, new_project, setup, toy
from core.db.repos import connections
from core.db.testing import Sessions
from core.integrations import sync, sync_queue
from core.integrations.conftest import EditToy
from inceptiq_sdk import Connection

__all__ = ["toy"]  # a fixture
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
OPENAPI = Path(__file__).resolve().parents[3] / "openapi.json"


def scope(*refs: str, enabled: bool = True) -> dict[str, object]:
    return {"scope": {"all": False, "resources": list(refs)}, "enabled": enabled}


@pytest.fixture
def code_toy(edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch) -> type[Connection]:
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "code"')
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415 - installed by the fixture

    return cast("type[Connection]", iq_toy.ToyConnection)  # type: ignore[attr-defined]


@pytest.fixture
def planning_toy(edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch) -> None:
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "planning"')
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")


async def scoped(api: Api, *refs: str) -> Setup:
    s = await setup(api)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)
    response = await s.http.put(s.row, json=scope(*refs), headers=s.ada)
    assert response.status_code == 200
    return s


def statuses(row: dict[str, object]) -> dict[str, str]:
    synced = cast("dict[str, dict[str, dict[str, str]]]", row["sync"])
    return {ref: r["status"] for ref, r in synced.get("resources", {}).items()}


async def is_queued(job: queue.Job, s: Setup, ref: str | None) -> bool:
    """Whether the job is queued, by queueing it again: refused while queued."""
    key = (
        sync_queue.key(s.cid, ref or "")
        if job is sync.sync_resource
        else f"purge:{s.cid}:{ref or '*'}"
    )
    again = await queue.enqueue(
        job,
        key=key,
        queue=sync_queue.QUEUE,
        project_id=s.pid,
        connection_id=s.cid,
        ref=ref,
    )
    return not again


@pytest.mark.usefixtures("code_toy")
async def test_saving_the_scope_queues_new_repos_and_sync_now_reports_already(
    api: Api,
) -> None:
    s = await scoped(api, "AC-1")
    (row,) = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    ).json()
    assert statuses(row) == {"AC-1": "queued"}

    eli = await bearer(s.http, "eli")  # an editor may sync; no body means all
    response = await s.http.post(f"{s.row}/sync", headers=eli)
    assert response.status_code == 202
    got = SyncOut.model_validate(response.json())
    assert (got.queued, got.already) == ([], ["AC-1"])

    bad = await s.http.post(f"{s.row}/sync", json={"refs": ["AC-2"]}, headers=s.ada)
    assert bad.status_code == 422
    val = await bearer(s.http, "val")
    assert (await s.http.post(f"{s.row}/sync", json={}, headers=val)).status_code == 403

    both = await s.http.put(s.row, json=scope("AC-1", "AC-2"), headers=s.ada)
    assert statuses(both.json()) == {"AC-1": "queued", "AC-2": "queued"}
    assert await is_queued(sync.sync_resource, s, "AC-2")


@pytest.mark.usefixtures("code_toy")
async def test_leaving_the_scope_or_disconnecting_queues_a_purge(api: Api) -> None:
    s = await scoped(api, "AC-1", "AC-2")
    narrowed = await s.http.put(s.row, json=scope("AC-2"), headers=s.ada)
    assert statuses(narrowed.json()) == {"AC-2": "queued"}
    assert await is_queued(sync.purge, s, "AC-1")
    assert (await s.http.delete(s.row, headers=s.ada)).status_code == 204
    assert await is_queued(sync.purge, s, None)


@pytest.mark.usefixtures("planning_toy")
async def test_a_planning_connection_syncs_its_models_and_never_purges(
    api: Api,
) -> None:
    """ADR 0006 §5: the same route, key and job for a planning model; a model that
    leaves the scope, or a disconnect, has no directory to purge."""
    s = await scoped(api, "AC-1", "AC-2")
    response = await s.http.post(f"{s.row}/sync", json={}, headers=s.ada)
    assert response.status_code == 202
    assert SyncOut.model_validate(response.json()).already == ["AC-1", "AC-2"]
    narrowed = await s.http.put(s.row, json=scope("AC-2"), headers=s.ada)
    assert statuses(narrowed.json()) == {"AC-2": "queued"}
    assert not await is_queued(sync.purge, s, "AC-1")
    assert (await s.http.delete(s.row, headers=s.ada)).status_code == 204
    assert not await is_queued(sync.purge, s, None)


@pytest.mark.usefixtures("planning_toy")
async def test_a_planning_connection_refuses_an_all_scope(api: Api) -> None:
    """ADR 0006 §8: "all" would read every model the token can, colleagues' too."""
    s = await setup(api)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)
    body: dict[str, object] = {"scope": {"all": True, "resources": []}, "enabled": True}
    response = await s.http.put(s.row, json=body, headers=s.ada)
    assert response.status_code == 422
    rows = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    ).json()
    assert rows[0]["scope"]["all"] is False


@pytest.mark.usefixtures("code_toy")
async def test_a_switched_off_or_dead_connection_answers_409(
    api: Api, db: Sessions
) -> None:
    s = await scoped(api, "AC-1")
    await s.http.put(s.row, json=scope("AC-1", enabled=False), headers=s.ada)
    off = await s.http.post(f"{s.row}/sync", json={}, headers=s.ada)
    assert (off.status_code, off.json()["detail"]) == (
        409,
        "The connection is switched off",
    )
    await s.http.put(s.row, json=scope("AC-1"), headers=s.ada)
    async with db() as session:
        await connections.mark_needs_reconnect(session, uuid.UUID(s.cid), "refused")
        await session.commit()
    dead = await s.http.post(f"{s.row}/sync", json={}, headers=s.ada)
    assert (dead.status_code, dead.json()["type"]) == (409, "reconnect_needed")


async def test_a_connection_without_code_answers_409(
    api: Api, toy: type[Connection]
) -> None:
    del toy
    s = await scoped(api, "AC-1")
    response = await s.http.post(f"{s.row}/sync", json={}, headers=s.ada)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "The connection holds nothing to sync",
    )


@pytest.mark.usefixtures("code_toy")
async def test_a_disabled_plugin_answers_its_own_409(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await scoped(api, "AC-1")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "")
    http = await api()
    ada = await bearer(http, "ada")
    response = await http.post(f"{s.row}/sync", headers=ada)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "The plugin isn't enabled",
    )


@pytest.mark.usefixtures("code_toy")
async def test_another_projects_connection_id_is_a_404(api: Api) -> None:
    """Project A's connection ID is a 404 through project B's route: isolation."""
    s = await scoped(api, "AC-1")
    other_pid = await new_project(s.http, s.ada, "other")
    cross = await s.http.post(
        f"/api/projects/{other_pid}/connections/{s.cid}/sync",
        json={},
        headers=s.ada,
    )
    assert cross.status_code == 404


@pytest.mark.usefixtures("code_toy")
async def test_unauthenticated_gets_401(api: Api) -> None:
    """POST sync without a bearer token returns 401."""
    s = await scoped(api, "AC-1")
    # A fresh client has no session cookie and no Bearer token.
    fresh = await api()
    response = await fresh.post(f"{s.row}/sync", json={})
    assert response.status_code == 401


async def test_sync_now_is_in_the_committed_contract() -> None:
    """``make gen-api`` was run: the committed ``openapi.json`` has the route as the app
    serves it, so the web's types match the response."""
    served = create_app(settings(ui_auth_users_json=USERS)).openapi()
    committed = json.loads(OPENAPI.read_text())
    path = "/api/projects/{project_id}/connections/{connection_id}/sync"
    assert committed["paths"][path] == served["paths"][path]
    for name in ("SyncIn", "SyncOut"):
        assert (
            committed["components"]["schemas"][name]
            == (served["components"]["schemas"][name])
        )
