"""A ticket project's sync (ADR 0011 §3, §4) on Postgres and Redis, through the one sync
job: full then incremental reads and the cursor, an unchanged tick at debug, the
key clash, and the intake: items against the rows held before the load, the cap,
held issues retried from stored rows, a failed receive storing nothing, the receiver
not yet wired, and the tickets cron. The plugin and the CR loop are fakes
(``tickets.py``)."""

import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import time_machine
from pydantic import JsonValue, SecretStr

from core import queue
from core.db import session_scope
from core.db.repos import connections, profile
from core.db.repos import tickets as repo
from core.db.rows import IntakeRule, IntegrationScope, NewConnection
from core.integrations import Registry, service, sync, sync_queue, ticket_sync, tickets
from core.integrations.tests.tickets import LENA, REF, SAM, T0, Receiver, Tracker, issue
from core.logging import captured

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
SYSTEM = "toy"
SAVED = datetime(2026, 11, 15, 8, tzinfo=UTC)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass
class World:
    project_id: uuid.UUID
    connection_id: uuid.UUID
    tracker: Tracker
    receiver: Receiver

    def args(self, *, incremental: bool = True) -> dict[str, Any]:
        return {
            "project_id": str(self.project_id),
            "connection_id": str(self.connection_id),
            "ref": REF,
            "incremental": incremental,
        }

    async def rule(self, filter_: str | None = "labels = intake") -> None:
        intake = IntakeRule(filter=filter_, since=SAVED) if filter_ else None
        scope = IntegrationScope(resources=[REF], intake=intake)
        async with session_scope() as s:
            await connections.put_scope(
                s, self.project_id, self.connection_id, scope=scope, enabled=True
            )


@pytest.fixture
async def world(
    engine_on: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    # The issues are stamped from T0 and the windows run on the worker's clock, so
    # the clock starts a minute after T0, inside the window overlap, and ticks: the
    # tests read the same at any hour.
    clock = time_machine.travel(T0 + timedelta(minutes=1), tick=True)
    clock.start()
    async with session_scope() as s:
        await profile.put_org(s, slug="kestrel", name="K")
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
        scope = IntegrationScope(resources=[REF])
        await connections.put_scope(s, project.id, row.id, scope=scope, enabled=True)
    built = World(project.id, row.id, Tracker(), Receiver())

    async def opened(registry: Registry, stored: Any) -> Tracker:
        del registry, stored
        return built.tracker

    monkeypatch.setattr(service, "open_connection", opened)

    def tickets(registry: Registry, plugin_id: str) -> str:
        del registry, plugin_id
        return "tickets"

    monkeypatch.setattr(service, "category", tickets)
    sync.configure(
        Registry.load((), {}),
        redis_url=os.environ["REDIS_URL"],
        index_slots=1,
        plan_embeddings=False,
    )
    ticket_sync.configure(on_tickets=built.receiver)
    await queue.connect(os.environ["REDIS_URL"])
    try:
        yield built
    finally:
        await queue.disconnect()
        clock.stop()


async def status(w: World) -> dict[str, JsonValue]:
    async with session_scope() as s:
        row = await connections.get_connection(s, w.project_id, w.connection_id)
    assert row is not None
    found = row.sync["resources"]
    assert isinstance(found, dict)
    got = found[REF]
    assert isinstance(got, dict)
    return got


async def held_keys(w: World) -> list[str]:
    async with session_scope() as s:
        rows = await repo.issues(
            s, w.project_id, SYSTEM, REF, [f"REQ-{n}" for n in range(1, 30)]
        )
    return sorted(rows)


async def test_a_full_read_then_incremental_ticks_and_an_unchanged_one_at_debug(
    world: World,
) -> None:
    for node in (issue("REQ-1"), issue("REQ-2", minute=5)):
        world.tracker.put(node)
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["issues"], got["components"], got["indexer"]) == (
        "ok",
        2,
        1,
        "tickets@1",
    )
    assert got["sha"] == "2026-11-15T09:05:00+00:00"
    assert world.tracker.queries[-1].updated_since is None
    world.tracker.changed = []
    with captured() as lines:
        await sync.sync_resource(**world.args())
    assert (await status(world))["status"] == "unchanged"
    since = world.tracker.queries[-1].updated_since
    assert since == datetime(2026, 11, 15, 9, 3, tzinfo=UTC)  # the cursor less 120 s
    loud = [x for x in lines if x["event"] == "plugin.sync"]
    assert all(x["log_level"] == "debug" for x in loud)  # filtered out when INFO
    world.tracker.put(issue("REQ-3", minute=9))
    del world.tracker.issues["REQ-1"]  # deleted upstream: kept until a full read
    world.tracker.changed = ["REQ-3"]
    await sync.sync_resource(**world.args())
    assert (await status(world))["issues"] == 3
    assert await held_keys(world) == ["REQ-1", "REQ-2", "REQ-3"]
    await sync.sync_resource(**world.args(incremental=False))
    assert await held_keys(world) == ["REQ-2", "REQ-3"]


async def test_keys_another_project_holds_here_are_a_key_clash(world: World) -> None:
    world.tracker.put(issue("REQ-1"))
    async with session_scope() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        await repo.load(
            s,
            org_id=row.org_id,
            project_id=row.project_id,
            connection_id=row.id,
            system=SYSTEM,
            object_="site-2/REQ",
            nodes=[issue("REQ-1", summary="the other site's")],
            observed_at=datetime.now(UTC),
            full=True,
        )
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["reason"], got["sha"]) == ("failed", "key_clash", None)


async def test_matches_become_items_against_the_rows_held_before_the_load(
    world: World,
) -> None:
    world.tracker.put(issue("REQ-1", text="Pay 8%."))
    await sync.sync_resource(**world.args(incremental=False))  # read for context only
    assert world.receiver.items == []
    await world.rule()
    world.tracker.matching = ["REQ-1"]
    with captured() as lines:
        await sync.sync_resource(**world.args())
    (opened,) = world.receiver.items
    assert (opened.kind, opened.text, opened.dedupe) == (
        "opened",
        "Pay 8% on closed deals\n\nPay 8%.",
        "toy:REQ-1",
    )
    assert opened.reporter == SAM
    assert (opened.ref.system, opened.ref.url) == (
        "toy",
        "https://tracker.example/REQ-1",
    )
    events = {str(x["event"]) for x in lines}
    assert not {"ticket.ingested", "ticket.held"} & events  # the CR loop logs them
    assert "Pay 8%" not in repr(lines)
    assert "Sam Reyes" not in repr(lines)
    world.receiver.items = []
    await sync.sync_resource(**world.args())  # the same tick again: the same CR
    assert [i.kind for i in world.receiver.items] == ["opened"]
    assert world.receiver.crs == {"REQ-1": "CR-2000"}

    world.receiver.items = []
    edited = issue(
        "REQ-1", text="Pay 9%.", minute=3, comments=(("c1", SAM), ("c2", LENA))
    )
    world.tracker.put(edited)
    world.tracker.editors["REQ-1"] = SAM
    await sync.sync_resource(**world.args())
    kinds = [(i.kind, i.author, i.dedupe) for i in world.receiver.items]
    hashed = edited.attrs["text_hash"]
    assert kinds == [
        ("opened", SAM, "toy:REQ-1"),
        ("edited", SAM, f"toy:REQ-1@{hashed}"),
        ("comment", SAM, "toy:REQ-1#cc1"),
        ("comment", LENA, "toy:REQ-1#cc2"),
    ]
    assert world.tracker.queries[-1].keys == ["REQ-1"]  # one changelog read
    world.receiver.items = []
    await sync.sync_resource(**world.args())  # already loaded: no second edit
    assert [i.kind for i in world.receiver.items] == ["opened"]


async def test_at_most_ten_new_crs_a_tick_and_the_rest_wait(world: World) -> None:
    await world.rule()
    for n in range(1, 12):
        world.tracker.put(issue(f"REQ-{n}", minute=n))
    world.tracker.matching = [f"REQ-{n}" for n in range(1, 12)]
    await sync.sync_resource(**world.args(incremental=False))
    assert len(world.receiver.crs) == 10
    assert "REQ-11" not in await held_keys(world)  # not reached: not loaded either
    assert (await status(world))["intake_through"] == "2026-11-15T09:10:00+00:00"
    await sync.sync_resource(**world.args())
    assert len(world.receiver.crs) == 11
    assert "REQ-11" in await held_keys(world)


async def test_an_unmapped_reporter_is_held_then_released_from_stored_rows(
    world: World,
) -> None:
    await world.rule()
    world.tracker.put(issue("REQ-1", reporter=LENA))
    world.tracker.put(issue("REQ-2", reporter=None))
    world.tracker.matching = ["REQ-1", "REQ-2"]
    world.receiver.unmapped = {LENA.account}
    with captured() as lines:
        await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert [(h["key"], h["reason"]) for h in got["held"]] == [  # type: ignore[index,union-attr]
        ("REQ-1", "unmapped_reporter"),
        ("REQ-2", "unmapped_reporter"),
    ]
    assert "Lena" not in str(got)  # the page joins names from the stored rows
    async with session_scope() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        shown = await tickets.held(s, row)
    assert [
        (h.key, h.summary, h.url, h.reporter_name, h.reporter_account) for h in shown
    ] == [
        (
            "REQ-1",
            "Pay 8% on closed deals",
            "https://tracker.example/REQ-1",
            "Lena Brandt",
            "acc-lena",
        ),
        (
            "REQ-2",
            "Pay 8% on closed deals",
            "https://tracker.example/REQ-2",
            None,
            None,
        ),
    ]
    assert all(h.held_since is not None for h in shown)
    first_since = shown[1].held_since  # REQ-2's
    assert [i.reporter for i in world.receiver.items] == [LENA, None]
    assert all(x["event"] != "ticket.held" for x in lines)  # the CR loop logs it
    world.tracker.matching, world.tracker.changed = [], []
    world.receiver.unmapped = set()  # an admin mapped her account
    reads = len(world.tracker.queries)
    await sync.sync_resource(**world.args())
    assert world.receiver.crs == {"REQ-1": "CR-2000"}
    assert all(not q.keys for q in world.tracker.queries[reads:])  # from stored rows
    assert [h["key"] for h in (await status(world))["held"]] == ["REQ-2"]  # type: ignore[index,union-attr]
    (still,) = (await status(world))["held"]  # type: ignore[misc]
    assert still["held_since"] == first_since.isoformat()  # type: ignore[index,union-attr,call-overload]


async def test_a_reply_past_awaiting_answers_is_listed_as_stored(world: World) -> None:
    await world.rule()
    world.tracker.put(issue("REQ-1"))
    world.tracker.matching = ["REQ-1"]
    await sync.sync_resource(**world.args(incremental=False))
    world.receiver.late = {"REQ-1"}
    world.tracker.put(issue("REQ-1", minute=2, comments=(("c9", SAM),)))
    await sync.sync_resource(**world.args())
    (stored,) = (await status(world))["stored"]  # type: ignore[misc]
    assert (stored["key"], stored["cr_id"]) == ("REQ-1", "CR-2000")  # type: ignore[index,call-overload]


async def test_a_failed_receive_stores_nothing_and_is_tried_again(world: World) -> None:
    await world.rule()
    world.tracker.put(issue("REQ-1"))
    world.tracker.matching = ["REQ-1"]
    world.receiver.fail = True
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["reason"]) == ("failed", "intake_failed")
    assert "down" not in str(got)
    assert await held_keys(world) == []
    world.receiver.fail = False
    await sync.sync_resource(**world.args())
    assert world.receiver.crs == {"REQ-1": "CR-2000"}


async def test_without_the_receiver_the_issues_load_and_the_status_says_why(
    world: World,
) -> None:
    await world.rule()
    ticket_sync.configure(on_tickets=None)
    world.tracker.put(issue("REQ-1"))
    world.tracker.matching = ["REQ-1"]
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["reason"], got["issues"]) == (
        "ok",
        "intake_not_wired",
        1,
    )
    assert all(q.filter is None for q in world.tracker.queries)


async def test_the_cron_queues_an_incremental_tick_per_project(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = sync.registry()
    monkeypatch.setattr(registry, "modes", lambda: {SYSTEM: "live"})
    key = sync_queue.key(str(world.connection_id), REF)
    await queue.abort(key, "tickets")
    await sync_queue.tick()
    assert await queue.pending(key, "tickets")
    assert not await queue.pending(key, "index")
    await queue.abort(key, "tickets")
    async with session_scope() as s:
        await connections.put_scope(
            s,
            world.project_id,
            world.connection_id,
            scope=IntegrationScope(resources=[REF]),
            enabled=False,
        )
    await sync_queue.tick()  # switched off: no tick
    assert not await queue.pending(key, "tickets")
