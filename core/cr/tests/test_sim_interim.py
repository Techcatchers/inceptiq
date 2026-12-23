"""ADR 0012 §12.15, show the runs while the evaluator scores: the provisional outcome
reaches ``on_runs`` once, before the evaluator's first call, and only when it will be
called; the phase is read from the row; Simulate's view and the stage read the interim
while it evaluates; nothing is approvable or built from an open row. Scripted model,
offline (the job's database side is ``test_sim_interim_db``)."""

from typing import Any, cast

import pytest

from core.agents.protolab import agent
from core.agents.protolab.tests.world import INPUTS
from core.cr import contract, sim_phase, sim_view, simulate
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.stage import stage_of
from core.cr.tests.fixture import CR, SOFIA
from core.cr.tests.simulation_factory import simulation_row
from core.cr.tests.test_prototype_pipeline import BROKEN, FakeSandbox
from core.cr.tests.test_stage import NOBODY, make, seen
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db.cr_rows import SimulationRow

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _with_callback(
    monkeypatch: pytest.MonkeyPatch, replies: dict[Any, Any]
) -> tuple[Outcome, list[tuple[Outcome, list[tuple[str, str]]]]]:
    """The two runs with ``on_runs``: each call gets the outcome and what the model
    had been asked so far."""
    fired: list[tuple[Outcome, list[tuple[str, str]]]] = []
    with scripted(monkeypatch, replies) as called:

        async def on_runs(provisional: Outcome) -> None:
            fired.append((provisional, list(called)))

        done = await simulate_inputs(
            Read(INPUTS, ["acme/comp"]),
            cast("Any", FakeSandbox()),
            "t" * 32,
            two=True,
            on_runs=on_runs,
        )
    return done, fired


async def test_on_runs_fires_once_after_the_runs_and_cases_before_the_evaluator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    done, fired = await _with_callback(monkeypatch, two_replies())
    (provisional, asked) = fired[0]
    assert len(fired) == 1
    assert sorted(asked) == sorted(
        [
            ("workhorse", "frame"),
            ("workhorse", "logic"),
            ("crosscheck", "logic"),
            ("crosscheck", "cases"),
        ]
    )  # the evaluator not yet asked
    assert provisional.outcome == "ok"
    assert provisional.evaluation is None
    assert provisional.pick_rows
    assert all(p.by == "code" for p in provisional.pick_rows)
    assert len(done.ledger) == len(provisional.ledger) + 2  # the evaluator's two
    assert done.ledger[: len(provisional.ledger)] == provisional.ledger
    assert provisional.matrix is not None
    assert done.matrix is not None
    assert provisional.matrix.cells == done.matrix.cells  # its pick equals code's


async def test_on_runs_never_fires_when_the_evaluator_isnt_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    _, fired = await _with_callback(monkeypatch, two_replies(run2=BROKEN))
    assert fired == []  # no system passed both runs: no evaluator, no interim


def _evaluating(**changes: object) -> SimulationRow:
    """A running row with its interim: the finished factory row's own columns."""
    done = simulation_row()
    view = {
        "at": done.started_at.isoformat(),
        "frame": done.frame,
        "records": done.records,
        "record_source": done.record_source,
        "runs": done.runs,
        "cells": done.cells,
        "picks": done.picks,
        "cases": done.cases,
        "baselines": done.baselines,
    }
    open_columns: dict[str, object] = {
        "outcome": None,
        "ended_at": None,
        "frame": None,
        "cells": None,
        "runs": [],
        "records": [],
        "picks": None,
        "evaluation": None,
        "canonical": None,
        "guessed": [],
        "interim": view,
    }
    return done.model_copy(update=open_columns | changes)


def test_the_phase_is_read_from_the_row() -> None:
    assert sim_phase.phase(simulation_row()) == "done"
    assert sim_phase.phase(simulation_row(outcome=None, ended_at=None)) == "running"
    row = _evaluating()
    assert sim_phase.phase(row) == "evaluating"
    shown = sim_phase.as_shown(row)
    assert (shown.cells, shown.frame) == (
        simulation_row().cells,
        simulation_row().frame,
    )
    assert shown.outcome is None  # still open: every other reader sees it so
    finished = simulation_row()
    assert sim_phase.as_shown(finished) is finished


def test_simulates_view_reads_the_interim_and_stays_running() -> None:
    out = sim_view.simulation_out(_evaluating())
    assert (out.state, out.phase) == ("running", "evaluating")
    assert (out.held, out.evaluation, out.asked) == (None, None, [])
    assert out.cells  # the runs' figures, as code picked them
    assert out.statement
    assert sim_view.simulation_out(simulation_row()).phase == "done"
    running = simulation_row(outcome=None, ended_at=None)
    assert sim_view.simulation_out(running).phase == "running"


def test_nothing_is_approvable_or_built_while_a_row_is_open() -> None:
    ready = simulation_row(guessed=[])
    bundle = make("in_business_review", newest=_evaluating(), simulation=ready)
    assert simulate.approvable(bundle) is None  # not even the earlier ok run
    cr = CR.model_copy(update={"fingerprint": ready.fingerprint})
    refused = contract._refusals(cr, _evaluating())  # pyright: ignore[reportPrivateUsage]
    assert refused == ["SIM-0001 hasn't finished"]


def test_row_10_says_the_evaluator_is_choosing_with_no_button() -> None:
    bundle = make("in_business_review", newest=_evaluating())
    got = stage_of(bundle, SOFIA.id)
    assert (got.step, got.state, got.label) == (
        "simulate",
        "running",
        "PROTOLAB is evaluating which run to pick",
    )
    assert got.detail is not None
    assert got.detail.startswith("Both runs finished · they agree on ")
    assert (got.action, got.since) == (None, _evaluating().started_at)
    assert seen(bundle, NOBODY.id)[2] == "PROTOLAB is evaluating which run to pick"
