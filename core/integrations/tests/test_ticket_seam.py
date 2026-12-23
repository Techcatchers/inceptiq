# ruff: noqa: F811  (the imported `world` fixture is used as a test argument)
"""QA additions for the CR-loop seam and the sync's failures (ADR 0011 §3, §4): a
receiver that breaks its contract fails the tick and loads nothing; a rate limit
then a good tick; the same tick twice hands over the same dedupe values."""

from collections.abc import Sequence

import pytest

from core.integrations import sync, ticket_sync
from core.integrations.tests.test_ticket_sync import (  # noqa: F401 - fixtures
    World,
    anyio_backend,  # pyright: ignore[reportUnusedImport]
    held_keys,
    status,
    world,  # pyright: ignore[reportUnusedImport]
)
from core.integrations.tests.tickets import issue
from core.integrations.tickets import Received, TicketItem
from inceptiq_sdk import RateLimited

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def _two(world: World) -> None:
    for n in (1, 2):
        world.tracker.put(issue(f"REQ-{n}", minute=n))
    world.tracker.matching = ["REQ-1", "REQ-2"]


def _bad(kind: str, good: Received | None = None):
    async def receive(items: Sequence[TicketItem]) -> list[Received]:
        got = [
            Received(
                key="REQ-9" if kind == "wrongkey" else i.ref.key,
                outcome="created",
                cr_id=f"CR-{n}",
            )
            for n, i in enumerate(items)
        ]
        return {"short": got[:-1], "long": [*got, got[0]], "wrongkey": got}[kind]

    return receive


@pytest.mark.parametrize("kind", ["short", "long", "wrongkey"])
async def test_a_broken_answer_fails_the_tick_loads_nothing_and_repeats(
    world: World, kind: str
) -> None:
    await world.rule()
    _two(world)
    ticket_sync.configure(on_tickets=_bad(kind))
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["reason"]) == ("failed", "intake_failed")
    assert await held_keys(world) == []
    ticket_sync.configure(on_tickets=world.receiver)
    await sync.sync_resource(**world.args())
    assert [i.dedupe for i in world.receiver.items] == ["toy:REQ-1", "toy:REQ-2"]
    assert len(world.receiver.crs) == 2


async def test_a_rate_limit_then_the_next_tick_is_ok(world: World) -> None:
    await world.rule()
    _two(world)
    world.tracker.error = RateLimited(30)
    await sync.sync_resource(**world.args(incremental=False))
    got = await status(world)
    assert (got["status"], got["reason"]) == ("failed", "rate_limited")
    world.tracker.error = None
    await sync.sync_resource(**world.args())
    assert (await status(world))["status"] == "ok"
    assert len(world.receiver.crs) == 2


async def test_the_same_tick_twice_repeats_dedupe_and_duplicates_nothing(
    world: World,
) -> None:
    await world.rule()
    _two(world)
    await sync.sync_resource(**world.args(incremental=False))
    first = [i.dedupe for i in world.receiver.items]
    await sync.sync_resource(**world.args(incremental=False))
    assert [i.dedupe for i in world.receiver.items] == first * 2
    assert await held_keys(world) == ["REQ-1", "REQ-2"]
    assert (await status(world))["issues"] == 2  # not 4
