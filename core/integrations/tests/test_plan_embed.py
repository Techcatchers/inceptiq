"""The embedding step of a planning model's sync (ADR 0006 §6), with
``IQ_PLAN_EMBEDDINGS`` on, on Postgres and Redis: only changed line items are
embedded, a failure stores nothing, the chunks go with the model, and another
project can't reach them (``what_it_reads`` too: ``evals/plan_search/tests``).
Renaming a module changes ``chunk_text`` and so is re-embedded. The embedder is
``core.llm.fake``'s, counted."""

import asyncio
import os
import uuid
from collections.abc import Sequence

import pytest

from core import llm
from core.db import session_scope
from core.db.repos import connections, plan
from core.db.rows import IntegrationScope
from core.integrations import Registry, plan_sync, sync, sync_queue
from core.integrations.tests.test_plan_sync import (
    MODEL,
    OTHER,
    World,
    item_count,
    status,
    world,
)
from core.llm import fake
from core.logging import captured
from core.tests.planning import ITEMS, batch

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
__all__ = ["world"]


@pytest.fixture
def calls(world: World, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Embeddings on, and every ``llm.embed`` call's texts."""
    seen: list[list[str]] = []

    async def counted(texts: Sequence[str]) -> list[list[float]]:
        seen.append(list(texts))
        return await fake.embed(texts)

    monkeypatch.setattr(llm, "embed", counted)
    sync.configure(
        Registry.load((), {}),
        redis_url=os.environ["REDIS_URL"],
        index_slots=1,
        plan_embeddings=True,
    )
    del world
    return seen


async def chunks(project_id: uuid.UUID) -> int:
    async with session_scope() as s:
        found = await plan.nearest(s, project_id, fake.vector("x"), limit=1000)
    return len(found)


async def test_only_changed_line_items_are_embedded(
    world: World, calls: list[list[str]]
) -> None:
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["indexer"], got["embedded"]) == (
        "ok",
        plan_sync.mapper(embeddings=True),
        len(ITEMS),
    )
    assert len(calls) == 1
    assert len(calls[0]) == len(ITEMS)
    assert await chunks(world.project_id) == len(ITEMS)

    world.version = "v2"  # moved, but no line item's text changed
    await sync.sync_resource(**world.args())
    assert (await status(world) or {})["embedded"] == 0
    assert len(calls) == 1

    changed = [(*ITEMS[3][:3], "Basis * 2"), *ITEMS[:3], *ITEMS[4:]]
    world.version, world.batch = "v3", batch(MODEL, "v3", items=changed)
    await sync.sync_resource(**world.args())
    assert (await status(world) or {})["embedded"] == 1
    assert calls[-1] == ["CALC Commission · Rate\nBasis * 2"]
    assert await chunks(world.project_id) == len(ITEMS)


async def test_an_embedding_failure_fails_the_sync_and_stores_nothing(
    world: World, calls: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(texts: Sequence[str]) -> list[list[float]]:
        calls.append(list(texts))
        msg = "embedding failed (APIConnectionError)"
        raise llm.EmbedError(msg)

    monkeypatch.setattr(llm, "embed", broken)
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"], got["sha"]) == (
        "failed",
        "embedding_failed",
        None,
    )
    assert got["error"] == plan_sync.REASONS["embedding_failed"]
    assert len(calls) == 1
    assert await item_count(world.project_id) == 0  # the load rolled back with it
    assert await chunks(world.project_id) == 0


async def test_chunks_go_with_the_model_and_stay_in_their_project(
    world: World, calls: list[list[str]]
) -> None:
    await sync.sync_resource(**world.args())
    await sync.sync_resource(**world.args(OTHER))
    assert await chunks(world.project_id) == 2 * len(ITEMS)
    assert await chunks(world.other_project_id) == 0  # and what_it_reads: evals/
    assert len(calls) == 2  # one per model

    async with session_scope() as s:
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
        await sync_queue.scope_changed(s, before, after)
    assert await chunks(world.project_id) == len(ITEMS)


async def test_a_renamed_module_re_embeds_its_line_items(
    world: World, calls: list[list[str]]
) -> None:
    """ADR 0006 §6 QA: ``chunk_text`` includes the module name, so renaming a module
    changes the text hash and ``stale_chunks`` detects the item as stale."""
    await sync.sync_resource(**world.args())
    assert len(calls) == 1
    assert len(calls[0]) == len(ITEMS)

    # Rename i1's module from "DAT Sales" to "DAT Sales v2"; only i1 and i2 share
    # that module. Only i1 is in this renamed_items list (i2 stays in "DAT Sales").
    renamed_items = [("i1", "DAT Sales v2", "Amount at Close", None), *ITEMS[1:]]
    world.version, world.batch = "v2", batch(MODEL, "v2", items=renamed_items)
    await sync.sync_resource(**world.args())

    assert (await status(world) or {})["embedded"] == 1
    assert calls[-1] == ["DAT Sales v2 · Amount at Close"]
    assert await chunks(world.project_id) == len(ITEMS)


async def test_the_embedding_calls_run_with_the_row_lock_free(
    world: World, calls: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The calls happen before the load's transaction: another session takes the
    connection's row lock meanwhile, and nothing is stored yet."""
    locked: list[bool] = []

    async def while_embedding(texts: Sequence[str]) -> list[list[float]]:
        calls.append(list(texts))
        async with asyncio.timeout(5), session_scope() as s:
            got = await connections.lock_connection(
                s, world.project_id, world.connection_id
            )
            locked.append(got is not None)
        assert await item_count(world.project_id) == 0
        return await fake.embed(texts)

    monkeypatch.setattr(llm, "embed", while_embedding)
    await sync.sync_resource(**world.args())
    assert locked == [True]
    assert (await status(world) or {})["status"] == "ok"
    assert await chunks(world.project_id) == len(ITEMS)


async def test_a_stalled_embedding_times_out_and_stores_nothing(
    world: World, calls: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def stalled(texts: Sequence[str]) -> list[list[float]]:
        calls.append(list(texts))
        await asyncio.Event().wait()  # never set: only the timeout ends it
        return []

    monkeypatch.setattr(llm, "embed", stalled)
    monkeypatch.setattr(plan_sync, "EMBED_TIMEOUT_S", 0.05)
    with captured() as lines:
        await sync.sync_resource(**world.args())
    got = await status(world)
    assert got is not None
    assert (got["status"], got["reason"]) == ("failed", "embedding_failed")
    event = next(line for line in lines if line["event"] == "plugin.sync")
    assert event["error"] == {"kind": "TimeoutError"}
    assert await item_count(world.project_id) == 0
    assert await chunks(world.project_id) == 0
