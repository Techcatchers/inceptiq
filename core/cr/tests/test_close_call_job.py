"""The close call in the simulate job's finishing transaction (ADR 0012 §12.8), on the
scratch Postgres: an open close call is asked once, blocking, priced from the two runs,
and the CR waits; the CR's one PROTOLAB round covers guesses and close calls together,
so after it a close call is left out of the contract with reason ``close_call``; an
answer that picks a run re-runs with no model and fixes the pick, and "Neither" makes
a full re-run. The two-run outcome is built from k = 3 runs with its picks set by hand
(``close_call_world.two_run``), with the stand-in sandbox."""

from dataclasses import replace

import pytest

from core.agents.protolab.tests.world import GROSS_TO_BE, INPUTS, TO_BE
from core.agents.testing import scripted_by_alias
from core.cr import conformance, pricing
from core.cr import contract_build as build
from core.cr.contract_schemas import Behaviour
from core.cr.prototype import store
from core.cr.prototype.inputs import Read
from core.cr.schemas import AnswerIn
from core.cr.tests.close_call_world import (
    FP,
    KEY,
    answer,
    back_to_review,
    cr,
    finish,
    reopened,
    state,
    two_run,
)
from core.cr.tests.test_prototype_pipeline import replies, simulate
from core.db import session_scope
from core.db.cr_rows import CrRow, NewQuestion
from core.db.repos import questions, simulations

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["cr"]  # the fixture


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_an_open_close_call_is_asked_once_priced_and_the_cr_waits(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = await two_run(monkeypatch)
    finished = await finish(cr, done, monkeypatch)
    assert (finished.close_calls_asked, finished.close_calls_left_out) == (1, 0)
    found, asked, (stored,) = await state(cr)
    q = asked[KEY]
    assert (q.detector, q.blocking, q.scope, q.status) == (
        "close_call",
        True,
        {"cr": cr.id},
        "asked",
    )
    assert q.routed_to == [cr.owner_id]  # no department matched: the requester's
    assert q.text.startswith("The two runs read acme/comp differently on ")
    runs = done.runs
    assert [(o["id"], o["rules"]) for o in q.options if isinstance(o, dict)] == [
        ("1", {"run": runs[0].logic[0].code_hash}),
        ("2", {"run": runs[1].logic[0].code_hash}),
    ]
    priced = [pricing.visible(o, FP) for o in q.options]
    assert all(p is not None and p.unit == "USD cents" for p in priced)
    assert (stored.question_id, stored.left_out) == (q.id, False)
    assert found.status == "awaiting_answers"
    assert await reopened(cr) == ["close_call"]  # only a close call waits

    # Not a real flow (nothing simulates a CR waiting for answers): a second finish at
    # the same fingerprint exercises the round alone, which is now used.
    await back_to_review(cr)
    again = await finish(cr, done, monkeypatch)
    assert (again.close_calls_asked, again.close_calls_left_out) == (0, 1)
    _, asked, (stored,) = await state(cr)
    assert [k for k in asked if k.startswith("reading.")] == [KEY]  # asked once


async def test_after_a_guess_round_a_close_call_is_left_out_of_the_contract(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as session:
        earlier = NewQuestion(
            seq=1,
            key="rules.window",
            scope={"cr": cr.id},
            text="Which window?",
            detector="guess_check",
            why="It moved a figure.",
            blocking=True,
            options=[],
            department_id=None,
            routed_to=[cr.owner_id],
            routing_reason="the requester's",
            status="confirmed",
        )
        await questions.add_question(session, cr.org_id, cr.id, earlier)
    await finish(cr, await two_run(monkeypatch), monkeypatch)
    found, asked, (stored,) = await state(cr)
    assert KEY not in asked
    assert (stored.left_out, stored.question_id) == (True, None)
    assert found.status == "in_business_review"  # it never blocks

    async with session_scope() as session:
        row = await simulations.latest_ok(session, cr.id)
    assert row is not None
    p = conformance.pinned(row)
    assert not isinstance(p, str)
    kept, left = build.outcomes(p)
    assert left
    assert all(e.reason.startswith("Close call: ") for e in left)
    behaviour = Behaviour(statement="Pay 8%", outcomes=kept, excluded=left)
    split = {e.scenario for e in left}
    reasons = {
        c.reason for c in conformance.cells(behaviour, p).cells if c.scenario in split
    }
    assert reasons == {"close_call"}


async def test_picking_a_run_reuses_with_no_model_and_moves_the_fingerprint(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = await two_run(monkeypatch)
    await finish(cr, done, monkeypatch)
    answered = await answer(cr, KEY, AnswerIn(option_id="2"))
    assert answered.fingerprint not in {None, FP}
    assert answered.status == "ready_to_explore"
    await back_to_review(cr)
    assert answered.fingerprint is not None
    async with session_scope() as session:
        prior = await simulations.latest_ok(session, cr.id)
    finished = await finish(
        cr, done, monkeypatch, answered.fingerprint
    )  # asserts no model call
    assert finished.close_calls_left_out == 0
    found, asked, (stored,) = await state(cr)
    assert (stored.run, stored.by, stored.verdict) == (1, "answer", "close_call")
    assert stored.question_id == asked[KEY].id
    assert found.status == "in_business_review"
    async with session_scope() as session:
        row = await simulations.latest_ok(session, cr.id)
    assert row is not None
    assert prior is not None
    assert (row.fingerprint, row.basis) == (answered.fingerprint, prior.basis)


async def test_neither_makes_a_full_rerun(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    await finish(cr, await two_run(monkeypatch), monkeypatch)
    text = "Neither: pay net of credits issued before the payout only"
    answered = await answer(cr, KEY, AnswerIn(other_text=text))
    await back_to_review(cr)
    assert answered.fingerprint is not None
    started = await store.start(cr.id, answered.fingerprint)
    assert started is not None
    assert (started.prior, dict(started.answered)) == (None, {})  # the basis moved
    assert started.lite is not None  # what the full run's frame and Logic read
    assert text in [d.value for d in started.lite.decisions]


async def test_an_old_k3_run_stores_no_picks_and_asks_nothing(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted_by_alias(monkeypatch, replies(TO_BE, GROSS_TO_BE, TO_BE)):
        done = await simulate(Read(INPUTS, ["acme/comp"]), two=False)  # an old row
    await finish(cr, replace(done, ledger=[]), monkeypatch)
    async with session_scope() as session:
        row = await simulations.latest_ok(session, cr.id)
        asked = await questions.list_questions(session, cr.id)
    assert row is not None
    assert row.picks is None
    assert row.canonical == done.canonical
    assert not [q for q in asked if q.detector == "close_call"]
