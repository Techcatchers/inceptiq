"""PROTOLAB's simulate job end to end (ADR 0012 §3, §4, §8.5) on the scratch Postgres,
the test Redis and the real sandbox container (built and run with compose's hardening,
as the attack tests do), with the model scripted per alias. The code system is the
test world's one function (the code index isn't on this machine); the rest of what
PROTOLAB reads is read from the CR."""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import cast

import pytest

from core import queue
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.tests.world import (
    GROSS_TO_BE,
    SYSTEM,
    TO_BE,
    frame,
    frame_dict,
    logic,
)
from core.agents.testing import scripted_by_alias
from core.blobs import BlobError
from core.cr import areas, pricing, prototype, sim_view
from core.cr.bundle import Bundle
from core.cr.prototype import inputs
from core.cr.stage_words import PROTOLAB_WHY
from core.db import session_scope
from core.db.cr_rows import CrRow, NewQuestion, NewSimulation
from core.db.repos import crs, profile, questions, simulations
from core.db.testing import grant, match
from core.index_store import IndexMissing
from core.logging import captured
from core.risk.routing import FLOOR_AREAS
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose"]  # fixtures
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("k3"),  # k = 3, as written; two runs: test_two_runs_job.py
]
FP = "f" * 64
OPTIONS = [
    {"id": "net", "text": "Net of credits"},
    {"id": "gross", "text": "Gross amount"},
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass(frozen=True)
class World:
    cr: CrRow


async def _cr() -> CrRow:
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=project.id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals, net of customer credits.",
            status="in_business_review",
            idempotency_key=None,
        )
        cr = await crs.update_cr(session, cr.id, fingerprint=FP)
        question = NewQuestion(
            seq=2,
            key="comp.credit_basis",
            scope={},
            text="Which amount does the rate apply to?",
            detector="vague",
            why="It changes the payout.",
            blocking=False,
            options=OPTIONS,  # pyright: ignore[reportArgumentType] - JSON
            department_id=None,
            routed_to=[],
            routing_reason="the comp owner's",
            status="asked",
        )
        await questions.add_question(session, org.id, cr.id, question)
    return cr


@pytest.fixture
async def world(
    engine_on: None, box: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    prototype.configure(box[1], runs_code=True, embeddings=False)

    async def code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [SYSTEM], [SYSTEM.ref.label]

    monkeypatch.setattr(inputs, "_code", code)
    await queue.connect(os.environ["REDIS_URL"])
    yield World(await _cr())
    await queue.disconnect()


def replies(*codes: str) -> dict[str, list[str]]:
    *workhorse, crosscheck = [logic(c).model_dump_json() for c in codes]
    return {
        "workhorse": [frame().model_dump_json(), *workhorse],
        "crosscheck": [crosscheck],
    }


async def test_it_simulates_in_the_sandbox_and_stores_every_run(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = f"simulate:{world.cr.id}:{FP}"
    assert await prototype.enqueue_if_needed(world.cr)
    assert await queue.pending(key)
    assert not await prototype.enqueue(world.cr.id, FP)  # the key is live
    await queue.abort(key)  # no worker here: the job runs inline below
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
    assert row is not None
    assert (row.outcome, row.canonical, len(row.agent_run_ids)) == ("ok", 0, 4)
    shown = sim_view.simulation_out(row)
    # S3's claim can't move, but its rate does (6% to 8%): it shows the change, so it
    # stays, its claim emptied (0.6.1's check 5)
    assert [s.id for s in shown.scenarios] == ["S1", "S2", "S3"]
    assert {(c.scenario, c.agreement) for c in shown.cells} == {
        ("S1", "agreed"),
        ("S2", "agreed"),
        ("S3", "agreed"),
    }
    s2 = next(c for c in shown.cells if c.scenario == "S2")
    assert (s2.as_is, s2.to_be) == (  # the sandbox's figures, as-is and to-be
        {"commission_cents": 600_000},
        {"commission_cents": 640_000},
    )
    steps = cast("list[dict[str, object]]", s2.trace.to_be)
    assert steps[-1]["label"] == "Commission"
    assert shown.sandbox_calls > 0
    assert [r.failures for r in shown.runs] == [[], [], []]
    assert shown.systems[0].sources[0].text.startswith("def compute")
    assert not await prototype.enqueue_if_needed(world.cr)  # ok at this fingerprint


async def test_k_run_disagreement_is_recorded_not_an_error(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, GROSS_TO_BE)):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    assert row.outcome == "ok"
    cells = {c.scenario: c for c in sim_view.simulation_out(row).cells}
    assert (cells["S2"].agreement, cells["S2"].votes) == ("majority", 2)
    assert cells["S2"].dissent[0].to_be == {"commission_cents": 800_000}


async def test_an_old_fingerprint_is_dropped_on_start(world: World) -> None:
    await prototype.simulate(cr_id=world.cr.id, fingerprint="0" * 64)
    async with session_scope() as session:
        assert await simulations.latest(session, world.cr.id, "0" * 64) is None
        assert await simulations.latest(session, world.cr.id, FP) is None


async def test_no_logic_is_an_outcome_with_a_finding(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nothing(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [], ["acme/comp"]

    monkeypatch.setattr(inputs, "_code", nothing)
    await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)  # no model is called
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    shown = sim_view.simulation_out(row)
    assert shown.state == "no_logic"
    assert shown.finding is not None
    assert shown.finding.read == ["acme/comp"]


async def test_a_failing_read_closes_the_row_as_an_error(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unreadable(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        msg = "the index is gone"
        raise OSError(msg)

    monkeypatch.setattr(inputs, "_code", unreadable)
    with pytest.raises(OSError, match="the index is gone"):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    assert (row.outcome, row.error_kind) == ("error", "OSError")  # never left running


@pytest.mark.parametrize(
    ("error", "kind"),
    [(IndexMissing(), "index_missing"), (BlobError("timeout"), "index_unavailable")],
)
async def test_an_index_that_cant_be_read_closes_the_row_with_its_kind(
    world: World, monkeypatch: pytest.MonkeyPatch, error: Exception, kind: str
) -> None:
    """ADR 0018 §4: the explored commit's index gone, or storage down, is the run's
    stated failure, with a why on the stage."""

    async def unindexed(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        raise error

    monkeypatch.setattr(inputs, "_code", unindexed)
    with pytest.raises(type(error)):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    assert (row.outcome, row.error_kind) == ("error", kind)
    assert kind in PROTOLAB_WHY


async def test_recover_closes_an_orphaned_run_and_queues_its_cr(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as session:
        orphan = await simulations.create(
            session, world.cr.org_id, world.cr.id, NewSimulation(fingerprint=FP)
        )
        assert await simulations.never_run(session, prototype.SIMULATES) == []
    monkeypatch.setattr(prototype, "ABANDON_S", -60)  # "started long ago"
    await prototype.recover()
    async with session_scope() as session:
        row = await simulations.get(session, orphan.id)
    assert row is not None
    assert (row.outcome, row.error_kind) == ("error", "abandoned")
    key = f"simulate:{world.cr.id}:{FP}"
    assert await queue.pending(key)  # abandoned counts as never run
    await queue.abort(key)


async def test_recover_queues_a_cr_with_no_stored_fingerprint(world: World) -> None:
    async with session_scope() as session:
        cr = await crs.update_cr(session, world.cr.id, fingerprint=None)
        assert (world.cr.id, None) in await simulations.never_run(
            session, prototype.SIMULATES
        )
        fp = await prototype.fingerprint_of(session, cr)
    await prototype.recover()
    key = f"simulate:{world.cr.id}:{fp}"
    assert await queue.pending(key)
    await queue.abort(key)
    async with session_scope() as session:  # once it ran there, recover leaves it
        await simulations.create(
            session,
            world.cr.org_id,
            world.cr.id,
            NewSimulation(fingerprint=fp, outcome="error"),
        )
        assert await simulations.ran_at(session, world.cr.id, fp)
    await prototype.recover()
    assert not await queue.pending(key)


ASSUMED_RATE = {"name": "rate", "value": 0.08, "source": {"assumed": [0.08, 0.1]}}


def guessing() -> dict[str, list[str]]:
    """The frame assumes the rate, which every run's to-be reads (ADR 0012 §5)."""
    params = [ASSUMED_RATE, *frame_dict()["params"][1:]]
    found = replies(TO_BE, TO_BE, TO_BE)
    found["workhorse"][0] = frame(params=params).model_dump_json()
    return found


async def test_a_guess_is_asked_once_priced_and_the_cr_waits_for_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted_by_alias(monkeypatch, guessing()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
        cr = await crs.get_cr(session, world.cr.id)
        found = {q.key: q for q in await questions.list_questions(session, world.cr.id)}
    assert row is not None
    assert cr is not None
    assert row.guessed == [{"param": "rate", "status": "asked", "question": "D3"}]
    asked = found["rules.rate"]
    assert (asked.detector, asked.blocking, asked.status) == (
        "guess_check",
        True,
        "asked",
    )
    assert asked.routed_to == [
        cr.owner_id
    ]  # no department in the project: the requester's
    assert "S1" in asked.why
    priced = [pricing.visible(o, FP) for o in asked.options]
    assert [p.figure if p else None for p in priced] == [1_800_000, 2_250_000]
    assert all(pricing.visible(o, FP) for o in found["comp.credit_basis"].options)
    assert cr.status == "awaiting_answers"
    assert sim_view.simulation_out(row).asked == ["D3"]


async def _finance(cr: CrRow) -> None:
    """Tomas signs off for Finance in the CR's project, and the Matcher's cache says
    the rate's area is Finance's (no floor matched)."""
    async with session_scope() as session:
        await profile.ensure_person(
            session, login="tomas", app_role="editor", seen=False
        )
        await grant(session, cr.org_id, cr.project_id, "tomas", ["Finance"])
        picks = {"rules.rate": "Finance", **dict.fromkeys(FLOOR_AREAS)}
        await match(session, cr.org_id, cr.project_id, picks)


async def test_a_guess_of_a_departments_area_is_proposed_and_still_waits(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0014's seam: the guess routes like any rule question. Finance isn't
    auto-routed, so it's proposed to the requester; ``waits`` counts ``proposed``, so
    the CR still goes back to waiting for answers."""
    await _finance(world.cr)
    with scripted_by_alias(monkeypatch, guessing()):  # every area cached: no fast call
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        cr = await crs.get_cr(session, world.cr.id)
        found = {q.key: q for q in await questions.list_questions(session, world.cr.id)}
    assert cr is not None
    asked = found["rules.rate"]
    assert (asked.status, asked.routed_to) == ("proposed", [cr.owner_id])
    assert asked.department_id is not None
    assert cr.status == "awaiting_answers"


async def test_a_failed_resolve_never_fails_the_run(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Matcher's cache can't be read or filled: the run is still ``ok`` and the
    guess goes to the requester; the failure is logged by kind only."""

    async def broken(*_: object) -> None:
        msg = "the cache is down"
        raise RuntimeError(msg)

    monkeypatch.setattr(areas, "_resolve", broken)
    with scripted_by_alias(monkeypatch, guessing()), captured() as logs:
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
        found = {q.key: q for q in await questions.list_questions(session, world.cr.id)}
    assert row is not None
    assert row.outcome == "ok"
    assert (found["rules.rate"].status, found["rules.rate"].routed_to) == (
        "asked",
        [world.cr.owner_id],
    )
    failed = [line for line in logs if line["event"] == "areas.resolve_failed"]
    assert [f["attrs"] for f in failed] == [{"kind": "RuntimeError"}]


async def test_after_its_one_round_a_guess_is_unresolved_never_asked(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as session:
        earlier = NewQuestion(
            seq=3,
            key="rules.window",
            scope={},
            text="Which window?",
            detector="guess_check",
            why="It moved a figure.",
            blocking=True,
            options=OPTIONS,  # pyright: ignore[reportArgumentType] - JSON
            department_id=None,
            routed_to=[world.cr.owner_id],
            routing_reason="the requester's",
            status="confirmed",
        )
        await questions.add_question(session, world.cr.org_id, world.cr.id, earlier)
    with scripted_by_alias(monkeypatch, guessing()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
        cr = await crs.get_cr(session, world.cr.id)
        keys = [q.key for q in await questions.list_questions(session, world.cr.id)]
    assert row is not None
    assert cr is not None
    assert row.guessed == [{"param": "rate", "status": "unresolved", "question": None}]
    assert "rules.rate" not in keys
    assert cr.status == "in_business_review"


async def test_a_cr_with_no_stored_fingerprint_gets_the_runs_and_prices_its_guess(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as session:
        await crs.update_cr(session, world.cr.id, fingerprint=None)
        cr = await crs.get_cr(session, world.cr.id)
        assert cr is not None
        fp = await prototype.store.fingerprint_of(session, cr)
    with scripted_by_alias(monkeypatch, guessing()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=fp)
    async with session_scope() as session:
        cr = await crs.get_cr(session, world.cr.id)
        found = {q.key: q for q in await questions.list_questions(session, world.cr.id)}
    assert cr is not None
    assert (cr.fingerprint, cr.status) == (fp, "awaiting_answers")
    asked = found["rules.rate"]
    assert asked.scope == {"cr": world.cr.id}  # never reused by another CR
    assert [pricing.visible(o, fp) is not None for o in asked.options] == [True, True]
    assert [o["value"] for o in asked.options if isinstance(o, dict)] == [0.08, 0.1]
