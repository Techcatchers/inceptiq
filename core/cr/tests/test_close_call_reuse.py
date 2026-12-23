"""A close call's answer that picks a run re-runs with no model (ADR 0012 §12.8), with
the stand-in sandbox: the two-run row's stored picks are copied across (never
recomputed from ``canonical``) and the answered system's is fixed to the chosen run,
whose figures the cells then show. An old k = 3 row re-runs as before."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Run
from core.agents.protolab.tests.world import GROSS_TO_BE, INPUTS, SYSTEM, TO_BE
from core.agents.testing import scripted_by_alias
from core.cr.prototype import reuse
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies, simulate
from core.db.cr_rows import SimulationRow

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written
CODE = SYSTEM.ref.id
LITE = replace(INPUTS, systems=())


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _row(done: Outcome, runs: list[Run], picks: list[Pick] | None) -> SimulationRow:
    assert done.frame is not None
    assert done.matrix is not None
    return SimulationRow(
        id="SIM-0001",
        org_id=uuid.uuid4(),
        cr_id="CR-1042",
        started_at=datetime.now(UTC),
        fingerprint="a" * 64,
        basis="b" * 64,
        outcome="ok",
        frame=done.frame.model_dump(mode="json"),
        records=[r.model_dump(mode="json") for r in done.records],
        runs=[r.model_dump(mode="json") for r in runs],
        cells=done.matrix.model_dump(mode="json"),
        canonical=done.canonical if picks is None else None,
        picks=None if picks is None else [p.model_dump(mode="json") for p in picks],
    )


async def _split(monkeypatch: pytest.MonkeyPatch) -> Outcome:
    """Run 1 reads net of credits, Run 2 gross: they differ where a deal has credits."""
    with scripted_by_alias(monkeypatch, replies(TO_BE, GROSS_TO_BE, TO_BE)):
        done = await simulate(Read(INPUTS, ["acme/comp"]))
    assert done.outcome == "ok", done.error_kind
    return done


async def test_picking_a_run_reuses_with_no_model_and_fixes_the_pick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _split(monkeypatch)
    two = done.runs[:2]
    asked = Pick(
        system=CODE, run=0, verdict="close_call", by="code", question_id="Q-1042-03"
    )
    prior = _row(done, two, [asked])
    chosen = {CODE: two[1].logic[0].code_hash}
    box = FakeSandbox()
    with scripted_by_alias(monkeypatch, {}) as called:
        again = await reuse.rerun(prior, [], LITE, cast("Any", box), chosen)
    assert called == []  # no model call
    assert box.calls > 0  # the sandbox runs the stored code
    assert again.outcome == "ok"
    assert again.canonical is None  # a two-run row's picks stand
    assert again.pick_rows is not None
    (fixed,) = again.pick_rows
    assert (fixed.run, fixed.by, fixed.verdict, fixed.question_id) == (
        1,
        "answer",
        "close_call",
        "Q-1042-03",
    )
    assert again.picks == {CODE: 1}
    assert again.matrix is not None
    marks = {c.agreement for c in again.matrix.cells}
    assert "close_call" not in marks
    assert "differ" in marks
    gross = {
        c.scenario: c.to_be.outputs for c in two[1].cells if c.system == CODE
    }  # the figures the person chose
    assert all(
        c.to_be == gross[c.scenario] and c.picked == 1 for c in again.matrix.cells
    )


async def test_with_no_answer_the_close_call_stands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _split(monkeypatch)
    two = done.runs[:2]
    asked = Pick(
        system=CODE, run=0, verdict="close_call", by="code", question_id="Q-1042-03"
    )
    again = await reuse.rerun(
        _row(done, two, [asked]), [], LITE, cast("Any", FakeSandbox())
    )
    assert again.pick_rows == [asked]  # ``finish`` leaves it out after the round
    assert again.matrix is not None
    assert "close_call" in {c.agreement for c in again.matrix.cells}


async def test_an_old_k3_row_reruns_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    done = await _split(monkeypatch)
    again = await reuse.rerun(
        _row(done, done.runs, None), [], LITE, cast("Any", FakeSandbox())
    )
    assert again.outcome == "ok"
    assert (again.canonical, again.pick_rows) == (done.canonical, None)
    assert again.matrix is not None
    assert done.matrix is not None
    assert again.matrix.cells == done.matrix.cells


async def test_a_two_run_rerun_sweeps_every_stored_case_past_fifty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A two-run row's stored frame can hold more than 50 scenarios (Run 2's cases and
    kept ones): its re-run sweeps them all; a k = 3 row keeps the cap of 50."""
    done = await _split(monkeypatch)
    assert done.frame is not None
    base = done.frame.scenarios[0]
    many = [base.model_copy(update={"id": f"S{i}"}) for i in range(1, 61)]
    wide = replace(done, frame=done.frame.model_copy(update={"scenarios": many}))
    seen: list[int] = []
    real = reuse.sweep_plan

    def spy(frame: Any, cap: int = 50, skip: Any = ()) -> Any:
        seen.append(cap)
        return real(frame, cap, skip)

    monkeypatch.setattr(reuse, "sweep_plan", spy)
    two = done.runs[:2]
    asked = Pick(system=CODE, run=0, verdict="close_call", by="code")
    await reuse.rerun(_row(wide, two, [asked]), [], LITE, cast("Any", FakeSandbox()))
    await reuse.rerun(_row(wide, done.runs, None), [], LITE, cast("Any", FakeSandbox()))
    assert seen == [60, 50]
