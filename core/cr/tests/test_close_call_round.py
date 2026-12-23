"""The CR's one PROTOLAB round with a guess and a close call together (ADR 0012 §5,
§12.8), on the scratch Postgres: both are asked in one finish and the CR waits with the
guess's reason; once both are answered, the guess moves the basis, so the re-run is a
full one whose runs hold other code. The person's run-pick is re-applied by code to the
run that reproduces the chosen figures, or, when none does, left out with its own
reason, never "nobody decided"."""

import pytest

from core.agents.protolab import cells
from core.cr import conformance
from core.cr import contract_build as build
from core.cr.prototype import store
from core.cr.schemas import AnswerIn
from core.cr.tests.close_call_world import (
    GROSS_AGAIN,
    KEY,
    ODD,
    answer,
    back_to_review,
    cr,
    finish,
    reopened,
    state,
    two_run,
)
from core.db import session_scope
from core.db.cr_rows import CrRow
from core.db.repos import simulations

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["cr"]  # the fixture
GUESS = "rules.rate"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _both_answered(cr: CrRow, monkeypatch: pytest.MonkeyPatch) -> str:
    """One finish asks the guess and the close call; the requester answers the rate
    and picks Run 2 (gross). Returns the fingerprint the full re-run runs at."""
    finished = await finish(cr, await two_run(monkeypatch, guessing=True), monkeypatch)
    assert (finished.guessed, finished.close_calls_asked) == (("asked",), 1)
    found, asked, _ = await state(cr)
    assert {GUESS, KEY} <= set(asked)
    assert found.status == "awaiting_answers"
    assert await reopened(cr) == ["guess_check"]  # one reopen, the guess's reason
    await answer(cr, GUESS, AnswerIn(option_id="1"))
    done = await answer(cr, KEY, AnswerIn(option_id="2"))
    assert done.status == "ready_to_explore"
    assert done.fingerprint is not None
    await back_to_review(cr)
    started = await store.start(cr.id, done.fingerprint)
    assert started is not None
    assert started.prior is None  # the rate moved the basis: a full re-run
    assert set(started.answered) == {KEY.removeprefix("reading.")}
    await store.fail(started, "test")  # ``finish`` opens the run's own row
    return done.fingerprint


async def test_a_run_pick_survives_a_full_rerun_by_its_figures(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    fp = await _both_answered(cr, monkeypatch)
    again = await two_run(monkeypatch, two=GROSS_AGAIN)  # other code, Run 2's figures
    finished = await finish(cr, again, monkeypatch, fp)
    assert (finished.close_calls_asked, finished.close_calls_left_out) == (0, 0)
    found, asked, (fixed,) = await state(cr)
    assert (fixed.run, fixed.by, fixed.verdict) == (1, "answer", "close_call")
    assert (fixed.question_id, fixed.left_out) == (asked[KEY].id, False)
    assert found.status == "in_business_review"
    async with session_scope() as session:
        row = await simulations.latest_ok(session, cr.id)
    assert row is not None
    p = conformance.pinned(row)
    assert not isinstance(p, str)
    marks = {c.agreement for c in p.matrix.cells}
    assert cells.CLOSE_CALL not in marks  # re-marked: someone chose
    assert all(c.picked == 1 for c in p.matrix.cells)


async def test_an_answer_no_new_run_reproduces_is_left_out_as_read_again(
    cr: CrRow, monkeypatch: pytest.MonkeyPatch
) -> None:
    fp = await _both_answered(cr, monkeypatch)
    again = await two_run(monkeypatch, two=ODD)  # still split, neither reads gross
    finished = await finish(cr, again, monkeypatch, fp)
    assert finished.close_calls_left_out == 1
    _, asked, (left,) = await state(cr)
    assert (left.left_out, left.read_again, left.question_id) == (
        True,
        True,
        asked[KEY].id,
    )
    async with session_scope() as session:
        row = await simulations.latest_ok(session, cr.id)
    assert row is not None
    p = conformance.pinned(row)
    assert not isinstance(p, str)
    _, excluded = build.outcomes(p, {left.system})
    assert excluded
    words = "answered, but the re-run read it differently again"
    assert all(words in e.reason for e in excluded)
