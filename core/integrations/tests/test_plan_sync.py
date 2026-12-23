"""A planning model's sync (ADR 0006 §5) on Postgres and Redis, through the one sync
job: a full sync storing the export's version, unchanged, a new mapper, scope refused
in core, the row-lock re-check, reason codes with no partial rows, scope removal, and
project isolation through the graph read and the facts. The plugin is a fake planning
connection over ``core.tests.planning``'s synthetic model."""

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

import pytest
from pydantic import JsonValue, SecretStr

from core import queue
from core.db import session_scope
from core.db.repos import connections, graph, plan, profile
from core.db.rows import IntegrationScope, NewConnection
from core.integrations import Registry, plan_sync, service, sync, sync_queue
from core.logging import captured
from core.tests.planning import ITEMS, batch
from inceptiq_sdk import Batch, Scope, UpstreamError

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
MODEL, OTHER, OUTSIDE = "w1/m1", "w1/m2", "w1/m9"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class SyncArgs(TypedDict):
    """``sync_resource``'s identifying arguments."""

    project_id: str
    connection_id: str
    ref: str


@dataclass
class World:
    project_id: uuid.UUID
    connection_id: uuid.UUID
    other_project_id: uuid.UUID
    revisions: list[str] = field(default_factory=list[str])
    exports: list[list[str]] = field(default_factory=list[list[str]])
    version: str = "v1"
    error: Exception | None = None
    batch: Batch | None = None
    during_export: Any = None

    def args(self, ref: str = MODEL) -> SyncArgs:
        return {
            "project_id": str(self.project_id),
            "connection_id": str(self.connection_id),
            "ref": ref,
        }


class FakePlanning:
    def __init__(self, world: World) -> None:
        self.world = world

    async def revision(self, resource: str) -> str:
        self.world.revisions.append(resource)
        return self.world.version

    async def export_config(self, scope: Scope) -> Batch:
        self.world.exports.append(scope.resources)
        if self.world.during_export is not None:
            await self.world.during_export()
        if self.world.error is not None:
            raise self.world.error
        (ref,) = scope.resources
        return self.world.batch or batch(ref, self.world.version)


@pytest.fixture
async def world(
    engine_on: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    async with session_scope() as s:
        await profile.put_org(s, slug="kestrel", name="K")
        project = await profile.create_project(s, name="Comp")
        other = await profile.create_project(s, name="Other")
        row = await connections.upsert_connection(
            s,
            project_id=project.id,
            plugin_id="toy",
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u",
                account="a",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
                access_token=SecretStr("t"),
                refresh_token=SecretStr("r"),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                refresh_expires_at=None,
            ),
            created_by="ada",
        )
        scope = IntegrationScope(resources=[MODEL, OTHER])
        await connections.put_scope(s, project.id, row.id, scope=scope, enabled=True)
    built = World(project.id, row.id, other.id)

    async def opened(registry: Registry, stored: Any) -> FakePlanning:
        del registry, stored
        return FakePlanning(built)

    monkeypatch.setattr(service, "open_connection", opened)

    def planning(registry: Registry, plugin_id: str) -> str:
        del registry, plugin_id
        return "planning"

    monkeypatch.setattr(service, "category", planning)
    sync.configure(
        Registry.load((), {}),
        redis_url=os.environ["REDIS_URL"],
        index_slots=1,
        plan_embeddings=False,
    )
    await queue.connect(os.environ["REDIS_URL"])
    yield built
    await queue.disconnect()


async def status(w: World, ref: str = MODEL) -> dict[str, JsonValue] | None:
    async with session_scope() as s:
        row = await connections.get_connection(s, w.project_id, w.connection_id)
    assert row is not None
    found = row.sync.get("resources", {})
    assert isinstance(found, dict)
    got = found.get(ref)
    assert got is None or isinstance(got, dict)
    return got


async def item_count(project_id: uuid.UUID) -> int:
    async with session_scope() as s:
        return len((await plan.plan_graph(s, project_id)).items)


async def test_a_sync_stores_the_exports_version_then_is_unchanged(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.batch = batch(MODEL, "v2")  # the model moved between the two calls
    with captured() as lines:
        await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["sha"], got["indexer"]) == ("ok", "v2", "plan@1")
    assert (got["modules"], got["line_items"], got["edges"], got["reason"]) == (
        3,
        7,
        13,
        None,
    )
    assert await item_count(world.project_id) == 7
    event = next(line for line in lines if line["event"] == "plugin.sync")
    assert (event["outcome"], event["attrs"]) == ("ok", {"status": "ok"})
    logged = repr(lines)
    assert all(name not in logged for _, _, name, _ in ITEMS)
    assert "DAT Sales" not in logged

    world.version = "v2"
    world.batch = None
    await sync.sync_resource(**world.args())
    assert (await status(world) or {})["status"] == "unchanged"
    assert (len(world.revisions), len(world.exports)) == (2, 1)  # one request
    monkeypatch.setattr(plan_sync, "MAPPER", "plan@2")
    await sync.sync_resource(**world.args())
    assert (await status(world) or {})["status"] == "ok"
    assert len(world.exports) == 2


async def test_a_ref_outside_the_scope_never_reaches_the_plugin(world: World) -> None:
    await sync.sync_resource(**world.args(OUTSIDE))
    assert (world.revisions, world.exports) == ([], [])
    assert await status(world, OUTSIDE) is None
    async with session_scope() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        with pytest.raises(plan_sync.OutOfScopeError):
            await plan_sync.sync_config(
                Registry.load((), {}), row, OUTSIDE, None, embeddings=False
            )
    assert world.revisions == []


async def test_a_batch_naming_another_model_stores_nothing(world: World) -> None:
    good = batch(MODEL, "v1")
    world.batch = good.model_copy(
        update={"nodes": [*good.nodes, batch(OUTSIDE, "v1").nodes[0]]}
    )
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"]) == ("failed", "out_of_scope")
    assert await item_count(world.project_id) == 0


@pytest.mark.parametrize(
    ("status_code", "code", "text"),
    [
        (403, "needs_workspace_admin", "workspace administrator"),
        (423, "model_locked", "locked"),
        (422, "model_archived", "archived"),
        (424, "model_offline", "offline"),
        (502, None, "the system answered with an error"),
    ],
)
async def test_a_refusal_fails_with_its_reason_and_keeps_the_last_good_rows(
    world: World, status_code: int, code: str | None, text: str
) -> None:
    await sync.sync_resource(**world.args())
    world.version = "v2"
    world.error = UpstreamError(status_code, "refused: Comm Basis", reason=code)
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"], got["sha"]) == (
        "failed",
        code or "upstream",
        None,
    )
    assert text in str(got["error"])
    assert "Comm Basis" not in json.dumps(got)
    async with session_scope() as s:
        graph = await plan.plan_graph(s, world.project_id)
    assert [m.version for m in graph.models] == ["v1"]  # no partial v2 rows

    world.error = UpstreamError(status_code, "x", reason=code)
    await sync.sync_resource(**world.args(OTHER))  # never synced: nothing at all
    assert (await status(world, OTHER) or {})["status"] == "failed"
    async with session_scope() as s:
        graph = await plan.plan_graph(s, world.project_id)
    assert {m.object for m in graph.models} == {MODEL}


async def test_a_model_that_left_the_scope_mid_export_is_not_loaded(
    world: World,
) -> None:
    async def narrow() -> None:
        async with session_scope() as s:
            scope = IntegrationScope(resources=[OTHER])
            await connections.put_scope(
                s, world.project_id, world.connection_id, scope=scope, enabled=True
            )

    world.during_export = narrow
    await sync.sync_resource(**world.args())
    assert (await status(world) or {}).get("status") != "ok"
    assert await item_count(world.project_id) == 0


async def test_scope_removal_deletes_rows_and_another_project_sees_nothing(
    world: World,
) -> None:
    await sync.sync_resource(**world.args())
    await sync.sync_resource(**world.args(OTHER))
    async with session_scope() as s:
        other = world.other_project_id
        found = await plan.plan_graph(s, world.project_id)
        assert len(found.items) == 2 * len(ITEMS)
        assert (await plan.plan_graph(s, other)).items == []
        refs = [i.ref for i in found.items]
        assert await plan.plan_facts(s, other, refs=refs) == []
        assert len(await plan.plan_facts(s, world.project_id, refs=refs)) == len(refs)

        before = await connections.get_connection(
            s, world.project_id, world.connection_id
        )
        assert before is not None
        await connections.put_scope(
            s,
            world.project_id,
            world.connection_id,
            scope=IntegrationScope(resources=[OTHER]),
            enabled=True,
        )
        after = await connections.get_connection(
            s, world.project_id, world.connection_id
        )
        assert after is not None
        change = await sync_queue.scope_changed(s, before, after)
    assert change.removed == [MODEL]
    async with session_scope() as s:
        graph = await plan.plan_graph(s, world.project_id)
    assert {m.object for m in graph.models} == {OTHER}
    assert await status(world) is None


async def test_a_disabled_connection_is_skipped_not_failed(world: World) -> None:
    """ADR 0006 §5: ``sync_resource`` for a planning model on a switched-off
    connection must return ``skipped``, not ``failed``: the index is left as-is."""
    await sync.sync_resource(**world.args())
    assert (await status(world) or {}).get("status") == "ok"
    # switch it off
    async with session_scope() as s:
        await connections.put_scope(
            s,
            world.project_id,
            world.connection_id,
            scope=IntegrationScope(resources=[MODEL, OTHER]),
            enabled=False,
        )
    await sync.sync_resource(**world.args())
    # the job finds enabled=False in _begin and returns skipped; the previously-ok
    # status is restored by _settle (it treats "skipped" mid-run as "keep the previous")
    final = await status(world)
    assert final is not None
    assert final.get("status") in {"ok", "queued"}  # previous status kept, not "failed"
    assert await item_count(world.project_id) == len(ITEMS)  # rows intact


async def test_rows_gone_behind_an_unchanged_status_are_read_again(
    world: World,
) -> None:
    """The status alone never makes a model unchanged: the graph must hold it."""
    await sync.sync_resource(**world.args())
    async with session_scope() as s:
        await graph.delete_object(s, world.project_id, "toy", MODEL)
    await sync.sync_resource(**world.args())
    assert (await status(world) or {})["status"] == "ok"
    assert len(world.exports) == 2
    assert await item_count(world.project_id) == len(ITEMS)


async def test_a_cancelled_model_sync_stores_its_reason_and_a_rerun_clears_it(
    world: World,
) -> None:
    async def cancel() -> None:
        raise asyncio.CancelledError

    world.during_export = cancel
    with pytest.raises(asyncio.CancelledError):
        await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"], got["error"]) == (
        "failed",
        "worker_stopped",
        "the worker stopped",
    )
    world.during_export = None
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"]) == ("ok", None)
