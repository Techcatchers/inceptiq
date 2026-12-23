"""ADR 0016 §7 end to end on the scratch Postgres (``-m integration``): a project with a
repo and a stored planning model explores with one scripted Linker call. With the
model maps on (LOGIQ 0.8.0), an area spans both, ``exploration.link`` round-trips its
``planning`` system (resolved line items, kept terms) and ``link.plan``, and Impact's
area names both kinds; off (as built today), the call holds no model map and
``link.plan`` is today's split. Either way PROTOLAB's read takes the stored choice by
ref with no embedding, with ``tried`` for a finding."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from core import llm, queue
from core.agents.testing import scripted
from core.cr import explore, explore_plan, impact_view
from core.cr.bundle import load
from core.cr.prototype import inputs
from core.cr.snapshot import link
from core.cr.tests.explore_world import (
    NET,
    World,
    connect,
    link_reply,
    make_world,
    new_cr,
    note_reply,
)
from core.db import session_scope
from core.db.repos import crs
from core.db.repos import plan as plan_repo
from core.knowledge import plan
from core.tests.conftest import remote
from core.tests.planning import SYSTEM, batch

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["remote"]  # the synthetic repo fixture
MODEL = "w1/comp"
BASIS = f"{MODEL}:line_item/i3"
LABEL = "Netting customer credits from a deal"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def world(
    engine_on: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    yield await make_world(tmp_path, monkeypatch)
    await queue.disconnect()


async def _with_a_model(world: World, remote: Path) -> None:
    connection = await connect(world, remote)
    async with session_scope() as session:
        await plan_repo.load_batch(
            session,
            org_id=world.org_id,
            project_id=world.project_id,
            connection_id=connection,
            system=SYSTEM,
            object_=MODEL,
            batch=batch(MODEL, "v3"),
            observed_at=datetime.now(UTC),
        )


async def _never(*_: object) -> list[list[float]]:
    raise AssertionError("PROTOLAB embeds nothing with a stored choice")


async def test_the_planning_choice_is_stored_and_protolab_reads_it_by_ref(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_plan, "SEND_MODEL_MAPS", True)
    await _with_a_model(world, remote[0])
    cr_id = await new_cr(world)
    reply = link_reply(
        (LABEL, [NET.partition(":")[2], "Comp Model / CALC Commission / Basis"]),
        terms=["credit", "net"],
    )
    with scripted(monkeypatch, [reply, note_reply()]) as calls:
        await explore.explore(cr_id=cr_id)
    assert len(calls) == 2  # the one Linker call, then the Explorer
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        bundle = await load(session, cr)
        slots = await crs.list_slots(session, cr_id)
    stored = link(bundle.explorations[0])
    assert stored is not None
    [code] = stored.code
    [model] = [s for s in stored.systems if s.kind == "planning"]
    assert (model.label, model.version, model.terms) == ("Comp Model", "v3", ["credit"])
    assert model.areas[0].resolved == [BASIS]
    assert code.areas[0].n == model.areas[0].n == 0  # one area across both
    assert stored.commits[MODEL] == "v3"
    assert stored.plan is not None
    assert (stored.plan.chosen_by, stored.plan.models) == ("areas", [MODEL])
    assert stored.plan.items[0] == BASIS
    [area] = impact_view.impact(bundle).areas
    assert (area.label, area.kinds) == (LABEL, ["code", "planning"])  # one area, both
    monkeypatch.setattr(llm, "embed", _never)
    read = await inputs.read(bundle, slots, embeddings=True)
    assert (read.plan_basis, read.plan_dropped) == ("link", 0)
    planning = [s for s in read.inputs.systems if s.ref.kind == "planning"]
    assert [s.ref.id for s in planning] == [f"plan:{MODEL}"]
    assert planning[0].pieces[0].ref == BASIS
    assert read.tried is not None
    assert read.tried.areas == [LABEL]
    assert "credit" in read.tried.terms


async def test_with_the_maps_off_todays_ranking_is_stored_and_read_by_ref(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_plan, "SEND_MODEL_MAPS", False)  # the kill switch
    await _with_a_model(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [link_reply(), note_reply()]) as calls:
        await explore.explore(cr_id=cr_id)
    assert '<map kind="planning"' not in str(
        calls[0]["messages"][-1]
    )  # the request only
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        bundle = await load(session, cr)
        slots = await crs.list_slots(session, cr_id)
        graph = await plan_repo.plan_graph(session, world.project_id)
    stored = link(bundle.explorations[0])
    assert stored is not None
    assert [s.kind for s in stored.systems] == ["code"]
    today = plan.search(graph, cr.text)  # embeddings are off on this worker
    assert stored.plan is not None
    assert (stored.plan.chosen_by, stored.plan.variant) == ("text", None)
    assert stored.plan.models == [MODEL]
    assert stored.plan.items == [i.ref for i in today.items]
    monkeypatch.setattr(llm, "embed", _never)
    read = await inputs.read(bundle, slots, embeddings=True)
    assert read.plan_basis == "link"
    planning = [s for s in read.inputs.systems if s.ref.kind == "planning"]
    assert [p.ref for p in planning[0].pieces][:3] == stored.plan.items[:3]
