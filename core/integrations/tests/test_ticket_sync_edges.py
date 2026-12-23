# ruff: noqa: F811  (the imported `world` fixture is used as a test argument)
"""A ticket project's sync at its edges (ADR 0011 §3, §4; the review of 15 Nov): no
suggestions after a ticket tick, a restricted issue's row deleted, no backlog through
a project added under an old rule, the cursor kept on a transient failure, a filter
that escapes its brackets, a rule removed, and a full read past the cap."""

import os
import uuid

import pytest
from pydantic import JsonValue

from core.db import session_scope
from core.db.repos import connections
from core.db.rows import IntegrationScope
from core.integrations import sync, sync_queue
from core.integrations.tests.test_ticket_sync import (  # noqa: F401 - fixtures
    REF,
    World,
    anyio_backend,  # pyright: ignore[reportUnusedImport]
    held_keys,
    status,
    world,  # pyright: ignore[reportUnusedImport]
)
from core.integrations.tests.tickets import LENA, issue
from inceptiq_sdk import RateLimited

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
OTHER = "site-1/OPS"


async def test_a_ticket_tick_never_starts_the_suggestions(world: World) -> None:
    """Review major 1: a ticket's cursor moves on every edit, and the suggestions'
    digest never reads tickets, so no settle of a ticket project calls them."""
    calls: list[uuid.UUID] = []

    async def on_synced(
        project_id: uuid.UUID, request_id: str | None, traceparent: str | None
    ) -> None:
        del request_id, traceparent
        calls.append(project_id)

    sync.configure(
        sync.registry(),
        redis_url=os.environ["REDIS_URL"],
        index_slots=1,
        plan_embeddings=False,
        on_synced=on_synced,
    )
    world.tracker.put(issue("REQ-1"))
    await sync.sync_resource(**world.args(incremental=False))
    world.tracker.put(issue("REQ-1", text="edited", minute=4))
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert (got["status"], got["sha"]) == ("ok", "2026-11-15T09:04:00+00:00")
    assert calls == []


async def test_an_issue_restricted_after_it_was_stored_loses_its_row(
    world: World,
) -> None:
    """Review major 2: an issue stored, then withheld (a security level set), has no
    row afterwards, and a held retry never makes a CR from the old row."""
    await world.rule()
    world.tracker.put(issue("REQ-1", reporter=LENA))
    world.tracker.put(issue("REQ-2"))
    world.tracker.matching = ["REQ-1"]
    world.receiver.unmapped = {LENA.account}
    await sync.sync_resource(**world.args(incremental=False))
    assert await held_keys(world) == ["REQ-1", "REQ-2"]
    assert [h["key"] for h in (await status(world))["held"]] == ["REQ-1"]  # type: ignore[index,union-attr]
    world.tracker.withheld = {"REQ-1"}
    world.tracker.matching, world.tracker.changed = [], []
    world.receiver.unmapped = set()
    world.receiver.items = []
    await sync.sync_resource(**world.args())
    assert await held_keys(world) == ["REQ-2"]
    assert world.receiver.items == []  # no CR from the withheld row
    assert (await status(world))["held"] == []


async def test_a_project_added_under_an_unchanged_rule_brings_no_backlog(
    world: World,
) -> None:
    """Review major 3: the rule's ``since`` is old, but a project added to the scope
    reads matches from the moment it was added."""
    await world.rule()
    async with session_scope() as s:
        before = await connections.get_connection(
            s, world.project_id, world.connection_id
        )
        assert before is not None
        rule = before.scope.intake
        scope = IntegrationScope(resources=[REF, OTHER], intake=rule)
        after = await connections.put_scope(
            s, world.project_id, world.connection_id, scope=scope, enabled=True
        )
        assert after is not None
        change = await sync_queue.scope_changed(s, before, after)
    assert change.added == [OTHER]
    world.tracker.put(issue("REQ-1", minute=-600))  # matched long ago
    world.tracker.matching = ["REQ-1"]
    args = world.args(incremental=False)
    args["ref"] = OTHER
    await sync.sync_resource(**args)
    assert world.receiver.items == []  # dropped: updated before the window


async def test_a_transient_failure_keeps_the_cursor(world: World) -> None:
    """Review minor 4: a rate limit after a good tick keeps ``sha``, so the next tick
    is incremental, not a full read."""
    world.tracker.put(issue("REQ-1"))
    await sync.sync_resource(**world.args(incremental=False))
    world.tracker.error = RateLimited(30)
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert (got["status"], got["reason"]) == ("failed", "rate_limited")
    assert got["sha"] == "2026-11-15T09:00:00+00:00"
    world.tracker.error = None
    await sync.sync_resource(**world.args())
    assert world.tracker.queries[-1].updated_since is not None


async def test_a_match_before_the_window_is_dropped_and_through_never_moves_back(
    world: World,
) -> None:
    """Review minor 6: a filter that escapes its brackets brings old issues."""
    await world.rule()
    world.tracker.put(issue("REQ-1", minute=-600))
    world.tracker.matching = ["REQ-1"]
    await sync.sync_resource(**world.args(incremental=False))
    assert world.receiver.items == []
    through = (await status(world))["intake_through"]
    assert isinstance(through, str)
    await sync.sync_resource(**world.args())
    later = (await status(world))["intake_through"]
    assert isinstance(later, str)
    assert later >= through


async def test_removing_the_rule_forgets_held_and_stored(world: World) -> None:
    """Review minor 11: a later rule doesn't retry stale held keys."""
    await world.rule()
    world.tracker.put(issue("REQ-1", reporter=LENA))
    world.tracker.matching = ["REQ-1"]
    world.receiver.unmapped = {LENA.account}
    await sync.sync_resource(**world.args(incremental=False))
    assert (await status(world))["held"] != []
    await world.rule(None)
    await sync.sync_resource(**world.args())
    got = await status(world)
    assert (got["held"], got["stored"], got["intake_through"]) == ([], [], None)


async def test_a_full_read_past_the_cap_keeps_the_rows_not_yet_reached(
    world: World,
) -> None:
    """Review minor 12: a pending issue's stored row stays, so its edit is still
    spotted when the intake reaches it."""
    for n in range(1, 12):
        world.tracker.put(issue(f"REQ-{n}", minute=n))
    await sync.sync_resource(**world.args(incremental=False))  # all 11 stored
    await world.rule()
    world.tracker.put(issue("REQ-11", text="edited", minute=20))
    world.tracker.matching = [f"REQ-{n}" for n in range(1, 12)]
    await sync.sync_resource(**world.args(incremental=False))
    assert "REQ-11" in await held_keys(world)  # kept, not deleted, not upserted
    world.receiver.items = []
    await sync.sync_resource(**world.args())
    assert [i.kind for i in world.receiver.items if i.ref.key == "REQ-11"] == [
        "opened",
        "edited",
    ]


async def test_only_a_full_read_marks_the_project_running(world: World) -> None:
    """The ticket screens' review: the 30-second tick keeps the last status and
    ``finished_at`` until it settles, so the page never reads every tick as a first
    read; a full read (first read, Sync now, a scope change) still says running."""
    seen: list[tuple[JsonValue, JsonValue]] = []

    async def look() -> None:
        got = await status(world)
        seen.append((got["status"], got.get("finished_at")))

    world.tracker.put(issue("REQ-1"))
    world.tracker.during = look
    await sync.sync_resource(**world.args(incremental=False))
    assert seen[-1][0] == "running"
    settled = (await status(world))["finished_at"]
    world.tracker.changed = []
    await sync.sync_resource(**world.args())
    assert seen[-1] == ("ok", settled)  # mid-tick: the last settle, untouched
    assert (await status(world))["status"] == "unchanged"


async def test_a_held_issue_that_becomes_a_cr_is_listed_as_released(
    world: World,
) -> None:
    """The ticket screens' review: ``released`` keeps ``{key, cr_id, at}`` for ten minutes
    after an admin maps the reporter, then a tick prunes it."""
    await world.rule()
    world.tracker.put(issue("REQ-1", reporter=LENA))
    world.tracker.matching = ["REQ-1"]
    world.receiver.unmapped = {LENA.account}
    await sync.sync_resource(**world.args(incremental=False))
    assert (await status(world))["released"] == []
    world.receiver.unmapped = set()
    world.tracker.matching, world.tracker.changed = [], []
    await sync.sync_resource(**world.args())
    (released,) = (await status(world))["released"]  # type: ignore[misc]
    assert (released["key"], released["cr_id"]) == ("REQ-1", "CR-2000")  # type: ignore[index,call-overload]
    old = {**released, "at": "2026-01-01T00:00:00+00:00"}  # type: ignore[dict-item]
    async with session_scope() as s:
        await connections.set_sync(
            s, world.project_id, world.connection_id, REF, {"released": [old]}
        )
    await sync.sync_resource(**world.args())
    assert (await status(world))["released"] == []
