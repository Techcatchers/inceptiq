"""The suggestion job end to end (ADR 0009 §1, §4, §5), on the scratch Postgres and the
test Redis with a scripted model: grounding drops and counts, the unchanged graph,
Refresh, the dismissed rule and its undo, a version that moves mid-run, the wait, and
what Home reads."""

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from pydantic import JsonValue, SecretStr

from core import queue, redis
from core.agents.testing import scripted
from core.cr import suggest, suggest_view
from core.db import session_scope
from core.db.repos import connections, graph, plan, profile, suggestions
from core.db.rows import IntegrationScope, NewConnection, RepoSync
from core.logging import captured
from core.tests.planning import SYSTEM, batch

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MODEL = "w1/m1"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass(frozen=True)
class World:
    org_id: uuid.UUID
    project_id: uuid.UUID
    connection_id: uuid.UUID


async def _status(w: World, patch: dict[str, JsonValue]) -> None:
    async with session_scope() as s:
        await connections.set_sync(s, w.project_id, w.connection_id, MODEL, patch)


@pytest.fixture
async def world(
    engine_on: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    stale = await redis.connect(os.environ["REDIS_URL"])
    await stale.flushdb()  # pyright: ignore[reportUnknownMemberType] - test db only
    await stale.aclose()
    await queue.connect(os.environ["REDIS_URL"])
    clock = [0.0]

    async def tick(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(suggest, "_clock", lambda: clock[0])
    monkeypatch.setattr(suggest, "_sleep", tick)
    async with session_scope() as s:
        org, _ = await profile.put_org(s, slug="k", name="K")
        project = await profile.create_project(s, name="Comp")
        row = await connections.upsert_connection(
            s,
            project_id=project.id,
            plugin_id=SYSTEM,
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
        await connections.put_scope(
            s,
            project.id,
            row.id,
            scope=IntegrationScope(resources=[MODEL]),
            enabled=True,
        )
        await plan.load_batch(
            s,
            org_id=org.id,
            project_id=project.id,
            connection_id=row.id,
            system=SYSTEM,
            object_=MODEL,
            batch=batch(MODEL, "v1"),
            observed_at=datetime.now(UTC),
        )
    w = World(org.id, project.id, row.id)
    await _status(w, {"status": "ok", "sha": "v1"})
    yield w
    await queue.disconnect()


def one(
    text: str, cites: Sequence[str], change_type: str = "logic_change"
) -> dict[str, object]:
    return {
        "text": text,
        "change_type": change_type,
        "cites": list(cites),
        "why": "Much reads it.",
    }


def reply(*suggested: dict[str, object]) -> str:
    return json.dumps({"suggestions": list(suggested)})


GOOD = reply(
    one("Make Basis leave out credits", ["n5"]),
    one("Let Rate depend on the region", ["n6"], "config_value"),
    one("Add a clawback on Payout", ["n7"], "new_capability"),
)


async def shown(w: World) -> suggest_view.SuggestionsOut:
    async with session_scope() as s:
        return await suggest_view.listing(s, w.project_id)


async def test_a_run_keeps_the_grounded_ones_and_counts_the_rest(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    mixed = reply(
        one("Make Basis leave out credits", ["n5"]),
        one("Let Rate depend on the region", ["n6"], "config_value"),
        one("Make Basis read the new ledger", ["n99"]),  # a made-up handle
        one("Pay 8% on Basis", ["n5"]),  # a figure no cited entry writes
    )
    with scripted(monkeypatch, [mixed]) as calls, captured() as lines:
        await suggest.suggest(project_id=str(world.project_id))
    assert len(calls) == 1
    sent = calls[0]["messages"][-1]["content"]
    assert "<graph>" in str(sent)
    (line,) = [x for x in lines if x["event"] == "suggest.run"]
    assert line["outcome"] == "ok"
    assert line["attrs"] == {
        "generated": 4,
        "kept": 2,
        "dropped_refs": 1,
        "dropped_numbers": 1,
        "dropped_dismissed": 0,
        "dropped_other": 0,
        "forced": False,
    }
    assert not any(
        "Basis" in json.dumps(x, default=str) for x in lines
    )  # no text logged
    out = await shown(world)
    assert out.state == "ready"
    assert [i.text for i in out.items] == [
        "Make Basis leave out credits",
        "Let Rate depend on the region",
    ]
    assert out.items[0].touches[0].model_dump() == {
        "kind": "line_item",
        "label": "Amount at Close",
        "parent": "Comp Model",
    }
    async with session_scope() as s:
        last = await suggestions.last_run(s, world.project_id, suggest.AGENT)
    assert last is not None
    run, stored = last
    assert (run.cr_id, run.model, run.outcome, stored) == (None, "everyday", "ok", True)
    assert run.prompt_hash is not None


async def test_an_unchanged_graph_makes_no_call_and_refresh_does(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    await _status(world, {"status": "unchanged", "sha": "v1"})
    with scripted(monkeypatch, []) as calls:
        await suggest.suggest(project_id=str(world.project_id))
    assert calls == []
    with scripted(monkeypatch, [GOOD]) as calls:
        await suggest.suggest(project_id=str(world.project_id), force=True)
    assert len(calls) == 1
    assert len((await shown(world)).items) == 3


async def test_a_dismissed_one_stays_gone_until_undone(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    first = (await shown(world)).items[0]
    async with session_scope() as s:
        assert await suggestions.dismiss(s, world.project_id, first.id)
        assert await suggestions.dismiss(s, world.project_id, first.id)  # a repeat
        assert not await suggestions.dismiss(s, uuid.uuid4(), first.id)
    again = reply(
        one("Make Basis net out every credit", ["n5"]),  # reworded, same type and cites
        one("Make Basis a setting per region", ["n5"], "config_value"),
        one("Add a clawback on Payout", ["n7"], "new_capability"),
    )
    with scripted(monkeypatch, [again]), captured() as lines:
        await suggest.suggest(project_id=str(world.project_id), force=True)
    (line,) = [x for x in lines if x["event"] == "suggest.run"]
    assert line["attrs"]["dropped_dismissed"] == 1  # pyright: ignore[reportIndexIssue]
    assert line["attrs"]["kept"] == 2  # pyright: ignore[reportIndexIssue]
    texts = [i.text for i in (await shown(world)).items]
    assert texts == ["Make Basis a setting per region", "Add a clawback on Payout"]
    async with session_scope() as s:
        assert await suggestions.undismiss(s, world.project_id, first.id)
        assert await suggestions.undismiss(s, world.project_id, first.id)
    assert first.id in [i.id for i in (await shown(world)).items]
    with scripted(monkeypatch, [again]), captured() as lines:
        await suggest.suggest(project_id=str(world.project_id), force=True)
    (line,) = [x for x in lines if x["event"] == "suggest.run"]
    assert line["attrs"]["dropped_dismissed"] == 0  # pyright: ignore[reportIndexIssue]


async def test_nothing_kept_clears_the_set_and_a_bad_reply_keeps_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    bad = '{"suggestions": []}'
    with scripted(monkeypatch, [bad, bad]) as calls:
        await suggest.suggest(project_id=str(world.project_id), force=True)
    assert len(calls) == 2  # the runtime's one retry
    out = await shown(world)
    assert (out.state, len(out.items)) == ("failed", 3)  # the stored set stays
    assert out.failed_at is not None
    dropped = reply(*[one("Make Basis leave out credits", ["n42"])] * 3)
    with scripted(monkeypatch, [dropped]):
        await suggest.suggest(project_id=str(world.project_id), force=True)
    out = await shown(world)
    assert (out.state, out.items, out.generated_at) == ("failed", [], None)


async def test_a_version_that_moves_mid_run_makes_a_second_pass(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads = [0]
    real = suggest._state  # pyright: ignore[reportPrivateUsage]

    async def state(project_id: uuid.UUID) -> list[RepoSync]:
        reads[0] += 1
        if reads[0] == 2:  # the read after the first pass
            await _status(world, {"status": "ok", "sha": "v2"})
        return await real(project_id)

    monkeypatch.setattr(suggest, "_state", state)
    with scripted(monkeypatch, [GOOD, GOOD]) as calls:
        await suggest.suggest(project_id=str(world.project_id))
    assert len(calls) == 2
    async with session_scope() as s:
        assert await suggestions.stored_snapshot(s, world.project_id) == {
            f"{world.connection_id}:{MODEL}": "v2"
        }


def reasons(lines: list[dict[str, object]]) -> list[object]:
    return [
        cast("dict[str, object]", x["attrs"])["reason"]
        for x in lines
        if x["event"] == "suggest.run"
    ]


async def test_busy_syncs_past_the_wait_and_a_tiny_graph_make_no_call(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _status(world, {"status": "running"})
    with scripted(monkeypatch, []) as calls, captured() as lines:
        await suggest.suggest(project_id=str(world.project_id))
    assert calls == []
    assert reasons(lines) == ["syncs_busy"]
    await _status(world, {"status": "ok", "sha": "v1"})
    async with session_scope() as s:
        await graph.delete_object(s, world.project_id, SYSTEM, MODEL)
    with scripted(monkeypatch, []) as calls, captured() as lines:
        await suggest.suggest(project_id=str(world.project_id))
    assert calls == []
    assert reasons(lines) == ["too_small"]


async def test_six_settles_queue_one_job_and_home_shows_it_preparing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(6):
        await suggest.on_synced(world.project_id, None, None)
    assert await queue.pending(suggest.key(world.project_id))
    assert not await suggest.enqueue(world.project_id, force=True)  # Refresh: 409
    assert (await shown(world)).state == "preparing"


async def test_a_cited_node_that_left_the_scope_hides_its_suggestion(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    async with session_scope() as s:
        await graph.delete_object(s, world.project_id, SYSTEM, MODEL)
        other = await profile.create_project(s, name="Other")
    assert (await shown(world)).items == []
    async with session_scope() as s:
        assert (await suggest_view.listing(s, other.id)).items == []


async def test_failed_at_persists_while_state_is_preparing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0009 §6: failed_at stays set while a retry is preparing."""
    # First run succeeds so there is something to show
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    # A bad reply causes a schema-invalid failure
    bad = '{"suggestions": []}'
    with scripted(monkeypatch, [bad, bad]):
        await suggest.suggest(project_id=str(world.project_id), force=True)
    out_before = await shown(world)
    assert out_before.state == "failed"
    assert out_before.failed_at is not None
    # Queue a new run (mimics Refresh or on_synced)
    await suggest.enqueue(world.project_id, force=True)
    out_during = await shown(world)
    # state flips to preparing, but failed_at stays
    assert out_during.state == "preparing"
    assert out_during.failed_at is not None, "failed_at must persist while preparing"


async def test_from_suggestion_with_a_dismissed_suggestion_marks_it_used(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0009 §6: mark_used has no dismissed_at filter, so a dismissed suggestion
    can be used as the starting point for a CR (provenance is preserved)."""
    with scripted(monkeypatch, [GOOD]):
        await suggest.suggest(project_id=str(world.project_id))
    first = (await shown(world)).items[0]
    async with session_scope() as s:
        # Dismiss it
        assert await suggestions.dismiss(s, world.project_id, first.id)
        # It is now hidden from the listing
        rows = await suggestions.listed(s, world.project_id)
        assert first.id not in [r.id for r in rows]
        # mark_used on a dismissed suggestion still returns True (row exists in project)
        assert await suggestions.mark_used(s, world.project_id, first.id)
        # used_at is now set; dismissed_at also stays set
        await s.commit()


async def test_a_cancel_mid_run_records_a_failed_run_and_logs_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEF-001: the job's timeout (a cancel) during the model call is recorded, so
    Home shows ``failed``, not a stale ``ready``."""

    async def cancelled(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise asyncio.CancelledError

    monkeypatch.setattr(suggest, "run", cancelled)
    with captured() as lines, pytest.raises(asyncio.CancelledError):
        await suggest.suggest(project_id=str(world.project_id))
    (line,) = [x for x in lines if x["event"] == "suggest.run"]
    assert (line["outcome"], line["error"]) == ("error", {"kind": "CancelledError"})
    out = await shown(world)
    assert (out.state, out.failed_at is not None) == ("failed", True)
    async with session_scope() as s:
        last = await suggestions.last_run(s, world.project_id, suggest.AGENT)
    assert last is not None
    assert (last[0].outcome, last[0].error_kind) == ("error", "CancelledError")


async def test_a_switched_off_connection_feeds_neither_the_digest_nor_the_version(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as s:
        await connections.put_scope(
            s,
            world.project_id,
            world.connection_id,
            scope=IntegrationScope(resources=[MODEL]),
            enabled=False,
        )
        state = await connections.project_sync_state(s, world.project_id)
    assert suggest.version(state) == {}
    with scripted(monkeypatch, []) as calls, captured() as lines:
        await suggest.suggest(project_id=str(world.project_id), force=True)
    assert calls == []
    assert reasons(lines) == ["too_small"]
