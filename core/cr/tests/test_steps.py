"""The Timeline's steps (17 Nov; 25 Nov): runs grouped by the step that ran them, with
code's sums and times; spend for admins only."""

import uuid
from datetime import UTC, datetime, timedelta

from core.cr.steps import group, merged, seconds
from core.db.cr_rows import AgentRunRow, SimulationStep
from core.db.repos.crs import LINKER, TITLER

T0 = datetime(2026, 11, 17, 9, tzinfo=UTC)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def run(
    start: float,
    agent: str,
    model: str,
    cost: int,
    *,
    trace: str | None = None,
    outcome: str | None = "ok",
    end: float | None = None,
    timed: bool = True,
    refusals: int = 0,
    error_kind: str | None = None,
) -> AgentRunRow:
    return AgentRunRow(
        id=uuid.uuid4(),
        cr_id="CR-1",
        agent=agent,
        version="0.1.0",
        model=model,
        prompt_hash=None,
        tokens_in=cost * 10,
        tokens_out=cost,
        cost_microusd=cost,
        trace_id=trace,
        started_at=at(start),
        ended_at=None if outcome is None else at(start + 1 if end is None else end),
        outcome=outcome,
        error_kind=error_kind,
        timed=timed,
        refusals=refusals,
    )


def sim(
    sim_id: str,
    runs: list[AgentRunRow],
    *,
    start: float = 0,
    end: float | None = 100,
    outcome: str | None = "ok",
    error_kind: str | None = None,
) -> SimulationStep:
    return SimulationStep(
        id=sim_id,
        started_at=at(start),
        ended_at=None if end is None else at(end),
        outcome=outcome,
        error_kind=error_kind,
        agent_run_ids=[r.id for r in runs],
    )


def test_no_runs_no_steps() -> None:
    assert group([], [], [], admin=True) == []


def test_runs_group_by_the_step_that_ran_them() -> None:
    read = run(0, "LOGIQ", "workhorse", 100, trace="t1")
    title = run(0, TITLER, "fast", 5, trace="t1")  # joins the read: one trace
    linker = run(60, LINKER, "fast", 3, trace="t3")  # joins the code read
    code = run(61, "LOGIQ", "workhorse", 200, trace="t3")
    frame = run(120, "PROTOLAB", "workhorse", 410_000, trace="t4")
    logic = [
        run(180, "PROTOLAB", "workhorse", 1, trace="t4"),
        run(180, "PROTOLAB", "variant", 120_000, trace="t4"),
        run(181, "PROTOLAB", "crosscheck", 200_000, trace="t4", outcome="error"),
    ]
    reread = run(240, "LOGIQ", "workhorse", 50, outcome=None)  # open
    rederive = [run(300, "PROTOLAB", "workhorse", 7, trace="t5") for _ in range(3)]
    runs = [read, title, linker, code, frame, *logic, reread, *rederive]
    simulated = sim("SIM-1", [frame, *logic], start=119, end=200)

    steps = group(runs, [simulated], [code.id], admin=True)

    assert [(s.label, s.agent, s.total_microusd, s.outcome) for s in steps] == [
        ("PROTOLAB re-derived", "PROTOLAB", 21, "ok"),
        ("LOGIQ re-read the request", "LOGIQ", 50, None),
        ("PROTOLAB simulated", "PROTOLAB", 730_001, "ok"),
        ("LOGIQ read the code", "LOGIQ", 203, "ok"),
        ("LOGIQ read the request", "LOGIQ", 105, "ok"),
    ]
    simulated_step = steps[2]
    assert simulated_step.models is not None
    assert [(m.alias, m.calls, m.failed) for m in simulated_step.models] == [
        ("workhorse", 2, 0),
        ("variant", 1, 0),
        ("crosscheck", 1, 1),
    ]
    assert simulated_step.id == str(frame.id)  # the step's first run
    assert (simulated_step.at, simulated_step.seconds) == (at(119), 81)  # its own
    assert simulated_step.simulation_id == "SIM-1"
    assert (steps[1].ended_at, steps[1].seconds) == (None, None)  # still running
    total = sum(s.total_microusd or 0 for s in steps)
    assert total == sum(r.cost_microusd for r in runs)


def test_a_lone_linker_reads_the_code_and_a_lone_titler_names_the_request() -> None:
    """Never "LOGIQ.linker ran": a Linker whose Explorer reused its reading."""
    steps = group(
        [run(0, TITLER, "fast", 1, trace="a"), run(5, LINKER, "fast", 1, trace="b")],
        [],
        [],
        admin=True,
    )
    assert [s.label for s in steps] == [
        "LOGIQ read the code",
        "LOGIQ named the request",
    ]


def test_one_trace_joins_each_small_run_to_its_nearest_step() -> None:
    """A request with a traceparent queues the read and the explore on one trace."""
    read = run(0, "LOGIQ", "workhorse", 1, trace="t", end=30)
    title = run(1, TITLER, "fast", 1, trace="t")
    linker = run(40, LINKER, "fast", 1, trace="t")
    code = run(45, "LOGIQ", "workhorse", 1, trace="t")
    steps = group([read, title, linker, code], [], [code.id], admin=True)
    assert [(s.label, s.models and [m.alias for m in s.models]) for s in steps] == [
        ("LOGIQ read the code", ["fast", "workhorse"]),
        ("LOGIQ read the request", ["workhorse", "fast"]),
    ]


def test_a_failed_step_shows_its_outcome_and_kind() -> None:
    failed = run(0, "LOGIQ", "workhorse", 30, outcome="schema_invalid")
    auth = run(10, "PROTOLAB", "workhorse", 0, outcome="error", error_kind="model_auth")
    steps = group(
        [failed, auth],
        [sim("SIM-2", [auth], start=9, outcome="error", error_kind="runs_failed")],
        [],
        admin=False,
    )
    assert [(s.label, s.outcome, s.error_kind) for s in steps] == [
        ("PROTOLAB simulated", "error", "runs_failed"),  # the simulation's own
        ("LOGIQ read the request", "schema_invalid", None),
    ]
    lone = group([auth], [sim("SIM-3", [auth], outcome="error")], [], admin=False)
    assert lone[0].error_kind == "model_auth"  # else the first failed call's


def test_a_queued_simulation_is_a_step_with_no_models() -> None:
    (step,) = group([], [sim("SIM-55", [], end=None, outcome=None)], [], admin=True)
    assert (step.id, step.label, step.models, step.ended_at) == (
        "SIM-55",
        "PROTOLAB simulated",
        [],
        None,
    )
    assert (step.outcome, step.total_microusd) == (None, 0)


def test_spend_models_and_calls_are_null_for_anyone_but_an_admin() -> None:
    runs = [run(0, "LOGIQ", "workhorse", 9, refusals=1)]
    (step,) = group(runs, [], [], admin=False)
    assert (step.models, step.total_microusd) == (None, None)
    assert (step.refused, step.seconds, step.outcome) == (1, 1, "ok")  # time for all
    (seen,) = group(runs, [], [], admin=True)
    assert seen.models is not None
    (detail,) = seen.models[0].calls_detail
    assert (detail.id, detail.refusals, detail.tries) == (runs[0].id, 1, 1)


def test_a_models_seconds_are_its_calls_union_and_null_when_untimed() -> None:
    parallel = [
        run(0, "PROTOLAB", "workhorse", 1, end=60),
        run(30, "PROTOLAB", "workhorse", 1, end=90),  # overlaps: counted once
        run(200, "PROTOLAB", "workhorse", 1, end=210),
        run(1, "PROTOLAB", "crosscheck", 1, end=300, timed=False),
    ]
    (step,) = group(parallel, [sim("SIM-4", parallel, end=300)], [], admin=True)
    assert step.models is not None
    assert [(m.alias, m.seconds) for m in step.models] == [
        ("workhorse", 100),
        ("crosscheck", None),
    ]
    assert step.timed is False


def test_no_run_is_counted_twice() -> None:
    frame = run(0, "PROTOLAB", "workhorse", 40, trace="t1")
    logic = run(1, "PROTOLAB", "variant", 2, trace="t1")
    steps = group(
        [frame, logic],
        [sim("SIM-1", [frame]), sim("SIM-2", [frame, logic], start=1)],
        [logic.id],
        admin=True,
    )
    assert [(s.id, s.total_microusd) for s in steps] == [
        (str(logic.id), 2),
        (str(frame.id), 40),
    ]


def test_each_rederivation_trace_is_its_own_step_and_no_trace_stands_alone() -> None:
    one = [run(0, "PROTOLAB", "workhorse", 1, trace="t1") for _ in range(3)]
    two = [run(60, "PROTOLAB", "workhorse", 2, trace="t2") for _ in range(3)]
    loose = [run(120, "PROTOLAB", "variant", 4), run(120, "PROTOLAB", "variant", 8)]
    steps = group([*one, *two, *loose], [], [], admin=True)
    assert sorted(s.total_microusd or 0 for s in steps) == [3, 4, 6, 8]
    assert {s.label for s in steps} == {"PROTOLAB re-derived"}


def test_windows_merge_into_their_union() -> None:
    windows = [(at(0), at(10)), (at(5), at(20)), (at(30), at(40)), (at(40), at(41))]
    assert merged(windows) == [(at(0), at(20)), (at(30), at(41))]
    assert seconds(windows) == 31
    assert seconds([]) == 0


def test_a_titler_failing_beside_a_read_that_held_never_fails_the_step() -> None:
    """Review, 25 Nov: the step's outcome is its anchor's; the Titler's timeout stays
    a failed call on its model, for admins."""
    read = run(0, "LOGIQ", "workhorse", 1, trace="t", end=30)
    late = run(1, TITLER, "fast", 1, trace="t", outcome="error", error_kind="Timeout")
    (step,) = group([read, late], [], [], admin=True)
    assert (step.label, step.outcome, step.error_kind) == (
        "LOGIQ read the request",
        "ok",
        None,
    )
    assert step.models is not None
    assert [(m.alias, m.failed) for m in step.models] == [("workhorse", 0), ("fast", 1)]
