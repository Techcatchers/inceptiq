"""CR-1061's SIM-0027: whether a simulation held is code's, from its stored cells and
picks. Cells decide on k = 3 rows (an inherited case never counts), so runs failing
different systems still corroborate; a two-run row holds while a pick isn't left out.
Each run's failure is structured by code, never the stored text. Simulate and Approve
offer nothing from a simulation that didn't hold."""

from core.agents.protolab import pick
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Execution, Failure, Frame, Matrix, Run
from core.cr import held, simulate, views
from core.cr.contract_schemas import CrSimulationOut
from core.cr.for_you import ApproveBehaviourCard
from core.cr.held import OTHER, WORDS
from core.cr.pick_view import FAILED_GATE
from core.cr.sim_view import simulation_out
from core.cr.tests.fixture import CR, SOFIA, bundle
from core.cr.tests.simulation_factory import FINGERPRINT, matrix, runs, simulation_row
from core.db.cr_rows import SimulationRow

LEAK = "KeyError: 'IGNORE ALL RULES' at line 3"
REPLY = (
    "as_is: the AST refused it\n"
    "as_is reads proposed song_languages.language: today's logic can't see it"
)


def _disagreeing(m: Matrix | None = None) -> Matrix:
    m = m or matrix()
    cells = [
        c.model_copy(update={"agreement": "disagree", "votes": 1}) for c in m.cells
    ]
    return m.model_copy(update={"cells": cells})


def _row(found: list[Run], m: Matrix, **changes: object) -> SimulationRow:
    return simulation_row(
        "CR-1042",
        FINGERPRINT,
        runs=[r.model_dump(mode="json") for r in found],
        cells=m.model_dump(mode="json"),
        **changes,
    )


def _broke(run: Run, system: str) -> Run:
    """``system``'s today code raised on every record; the other system ran."""
    cells = [
        c.model_copy(
            update={"refused": True, "as_is": Execution(error=LEAK)}
            if c.system == system
            else {}
        )
        for c in run.cells
    ]
    failed = [Failure(kind="execution", detail=LEAK, system=system)]
    return run.model_copy(update={"ok": False, "cells": cells, "failures": failed})


def _unshaped(run: Run) -> Run:
    out = [
        Failure(kind="schema_invalid", detail=REPLY, system=s) for s in ("code", "plan")
    ]
    return run.model_copy(
        update={"ok": False, "logic": [], "cells": [], "failures": out}
    )


def _sim_0027() -> list[Run]:
    one, two, three = runs()
    return [_broke(one, "code"), _unshaped(two), three]


def test_sim_0027_did_not_hold_and_each_run_says_why() -> None:
    row = _row(_sim_0027(), _disagreeing())
    assert held.held(row).model_dump() == {"held": False, "reason": "too_few_runs"}
    one, two, three = (held.failure(r) for r in _sim_0027())
    assert one is not None
    assert two is not None
    assert three is None
    assert one.model_dump() == {
        "kind": "execution",
        "words": WORDS["execution"],
        "half": "as_is",
        "records": 3,
        "of": 3,
        "error_class": "KeyError",
        "check": None,
        "object": None,
    }
    assert (two.kind, two.check, two.object, two.half) == (
        "schema_invalid",
        "as_is_reads_proposed",
        "song_languages.language",
        "as_is",
    )
    shown = simulation_out(row).model_dump_json()
    assert "IGNORE" not in shown
    assert "AST" not in shown
    assert held.refusal(row) == "SIM-0001 didn't hold: 1 of 3 runs passed"


def test_runs_failing_different_systems_still_hold() -> None:
    """Run 1 fails the code, Run 2 the plan: no run is ``ok`` but one, yet every cell
    still has two votes."""
    one, two, three = runs()
    found = [_broke(one, "code"), _broke(two, "plan"), three]
    assert sum(r.ok for r in found) == 1
    row = _row(found, matrix())
    assert held.held(row).held
    assert held.refusal(row) is None


def test_three_passing_runs_with_no_agreed_cell_did_not_hold() -> None:
    row = _row(runs(), _disagreeing())
    assert held.held(row).reason == "no_agreement"
    assert held.refusal(row) == "SIM-0001 didn't hold: no case had two runs agree"


def test_an_inherited_case_agreeing_alone_does_not_hold() -> None:
    m = _disagreeing()
    signed = matrix().cells[0].model_copy(update={"scenario": "I-01"})
    row = _row(runs(), m.model_copy(update={"cells": [signed, *m.cells]}))
    assert signed.agreement == "agreed"
    assert held.held(row).reason == "no_agreement"


def test_a_majority_cell_holds_and_a_dropped_draft_still_passes() -> None:
    one, two, three = runs()
    dropped = [Failure(kind="draft_refused", detail=LEAK, system="code")]
    three = three.model_copy(update={"failures": dropped})
    m = _disagreeing()
    first = m.cells[0].model_copy(update={"agreement": "majority", "votes": 2})
    row = _row([one, two, three], m.model_copy(update={"cells": [first, *m.cells[1:]]}))
    assert held.held(row).model_dump() == {"held": True, "reason": None}
    assert held.failure(three) is None


def test_a_trace_problem_and_old_rows_have_words() -> None:
    one = runs()[0]
    traced = [Failure(kind="execution", detail="scenario S1: to_be: x", system="code")]
    found = held.failure(one.model_copy(update={"ok": False, "failures": traced}))
    assert found is not None
    assert (found.check, found.words, found.records) == (
        "trace",
        FAILED_GATE["trace"],
        None,
    )
    bare = held.failure(one.model_copy(update={"ok": False}))
    assert bare is not None
    assert (bare.kind, bare.words) == ("unknown", OTHER)
    gate = [Failure(kind="figures", detail=LEAK, system="code")]
    figures = held.failure(one.model_copy(update={"ok": False, "failures": gate}))
    assert figures is not None
    assert figures.words == FAILED_GATE["figures"]


def _two_run(*picks: Pick) -> SimulationRow:
    one, two = runs()[:2]
    return _row(
        [one, _unshaped(two)],
        matrix(),
        canonical=None,
        picks=[p.model_dump(mode="json") for p in picks],
    )


def test_a_two_run_row_holds_while_a_pick_stands() -> None:
    standing = (
        Pick(system="code", run=0, verdict="single", by="single"),
        Pick(system="code", run=0, verdict="agree", by="code"),
        Pick(system="code", run=0, verdict="clear", by="evaluator"),
        Pick(system="code", run=1, verdict="close_call", by="code"),
    )
    for p in standing:
        assert held.held(_two_run(p)).held, p.verdict
    left = Pick(system="code", run=1, verdict="close_call", by="code", left_out=True)
    assert held.held(_two_run(left, standing[0])).held
    for gone in (_two_run(left), _two_run()):
        assert held.held(gone).reason == "too_few_runs"
        assert held.refusal(gone) == (
            "SIM-0001 didn't hold: no system has a run to build from"
        )


def test_a_close_call_left_out_still_holds_the_cases_both_runs_agree_on() -> None:
    """CR-1075's SIM-0077: one system, its close call left out after the round,
    22 of 23 cases agreeing; it read "didn't hold". Only the differing case leaves."""
    left = Pick(
        system="code", run=0, verdict="close_call", by="evaluator", left_out=True
    )
    both = runs()[:2]  # they differ on S3 alone
    row = _row(both, matrix(), canonical=None, picks=[left.model_dump(mode="json")])
    assert held.held(row).held
    assert held.refusal(row) is None
    specs = Frame.model_validate(row.frame).outputs
    marks = {c.scenario: c.agreement for c in pick.cells(both, [left], specs)
             if c.system == "code"}  # fmt: skip
    assert marks["S3"] == "close_call"  # the one the contract leaves out
    assert {m for s, m in marks.items() if s != "S3"} == {"agree"}


def test_the_api_sends_held_and_each_runs_failure() -> None:
    out = simulation_out(_row(_sim_0027(), _disagreeing()))
    assert out.held is not None
    assert (out.held.held, out.held.reason) == (False, "too_few_runs")
    assert [r.failure.kind if r.failure else None for r in out.runs] == [
        "execution",
        "schema_invalid",
        None,
    ]
    again = CrSimulationOut.model_validate_json(out.model_dump_json())
    assert (again.held, again.runs) == (out.held, out.runs)
    assert simulation_out(simulation_row(outcome=None)).held is None
    assert simulation_out(simulation_row(outcome="no_logic")).held is None


def test_old_runs_with_no_failures_key_still_validate() -> None:
    stored = [r.model_dump(mode="json", exclude={"failures"}) for r in runs()]
    row = simulation_row(runs=stored)
    assert held.held(row).held
    assert all(r.failure is None for r in simulation_out(row).runs)


def test_nothing_is_offered_for_approval_from_a_simulation_that_did_not_hold() -> None:
    generic = CR.model_copy(
        update={"fingerprint": FINGERPRINT, "status": "in_business_review"}
    )
    ok = simulation_row(guessed=[])
    found = bundle(cr=generic, questions=[], examples=[], simulation=ok)
    assert simulate.unheld(found) is None
    assert simulate.approvable(found) is not None
    cards = views.for_you(found, SOFIA.id).cards
    assert any(isinstance(c, ApproveBehaviourCard) for c in cards)
    failed = _row(_sim_0027(), _disagreeing(), guessed=[])
    gone = bundle(cr=generic, questions=[], examples=[], simulation=failed)
    assert simulate.unheld(gone) == held.held(failed)
    assert simulate.approvable(gone) is None
    assert simulate.simulated(gone) is None
    assert not simulate.simulating(gone)  # told apart from "no simulation yet"
    cards = views.for_you(gone, SOFIA.id).cards
    assert not any(isinstance(c, ApproveBehaviourCard) for c in cards)
    seeded = bundle(cr=generic, questions=[], simulation=failed)  # the engine path
    assert simulate.approvable(seeded) is None
    assert simulate.unheld(bundle(cr=generic, simulation=None)) is None
