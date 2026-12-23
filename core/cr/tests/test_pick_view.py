"""ADR 0012 §12.9: ``picked`` replaces ``canonical`` for every reader. An old k = 3 row
(``canonical``, no picks) still renders as before, and a two-run row's systems each
follow their own picked run: the pinned logic, the contract's code hash, the flow's
cells, Try your own's shown run and pricing. The API's pick, evaluation, matrix and gate
fields are code's, from the stored columns."""

from typing import Any

from core.agents.protolab import cells, pick
from core.agents.protolab.case_schemas import Cases, StoredCases
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import code_hash
from core.cr import conformance, flow, pick_view, pricing
from core.cr.pricing import Swept
from core.cr.sim_view import simulation_out
from core.cr.tests.fixture import question
from core.cr.tests.simulation_factory import (
    AS_IS,
    FINGERPRINT,
    TO_BE_BY_RUN,
    matrix,
    runs,
    simulation_row,
)
from core.db.cr_rows import SimulationRow

PICKS = [
    Pick(
        system="code",
        run=1,
        verdict="clear",
        by="evaluator",
        substance=[7, 11.5],
        total=[13, 19.5],
    ),
    Pick(
        system="plan",
        run=0,
        verdict="close_call",
        by="evaluator",
        substance=[11, 10.5],
        total=[18, 17.5],
        question_id="Q-1042-03",
    ),
]


def _side(score: int, reason: str, *scenarios: str) -> dict[str, Any]:
    return {"score": score, "reasons": [reason], "scenarios": list(scenarios)}


def _order(code: tuple[int, int], plan: tuple[int, int], first: str) -> dict[str, Any]:
    """One order's logic scores ``(a, b)`` per system; params and edge cases 4 each."""

    def sections(logic: tuple[int, int], system: str) -> list[dict[str, Any]]:
        a, b = logic
        return [
            {
                "section": "logic",
                "a": _side(a, f"{first} a reads {system}", "S3"),
                "b": _side(b, f"{first} b reads {system}", "S3"),
                "pick": "a" if a > b else "b" if b > a else "both",
            },
            *(
                {
                    "section": name,
                    "a": _side(4, f"{first} a {name}"),
                    "b": _side(4, f"{first} b {name}"),
                    "pick": "both",
                }
                for name in ("params", "edge_cases")
            ),
        ]

    return {
        "systems": [
            {"system": "code", "sections": sections(code, "code")},
            {"system": "plan", "sections": sections(plan, "plan")},
        ],
        "coverage": [
            {"scenario": "S1", "verdict": "keep"},
            {"scenario": "S2", "verdict": "duplicate", "of": "S1"},
        ],
        "overall": {"pick": "tie", "reasons": ["close on the plan"]},
    }


def two_run_row(**changes: object) -> SimulationRow:
    """Runs 1 and 2 of the factory; the code from Run 2 (clear), the plan a close call
    on Run 1."""
    two = runs()[:2]
    cells = [
        c.model_copy(update={"agreement": "differ", "votes": None, "picked": 0})
        for c in matrix().cells
    ]
    values: dict[str, object] = {
        "runs": [r.model_dump(mode="json") for r in two],
        "cells": matrix().model_copy(update={"cells": cells}).model_dump(mode="json"),
        "canonical": None,
        "picks": [p.model_dump(mode="json") for p in PICKS],
        "evaluation": {
            "alias": "evaluator",
            "version": "0.4.0",
            # order 1: Run 1 is a; order 2: Run 2 is a
            "orders": [_order((1, 4), (4, 3), "o1"), _order((3, 2), (4, 4), "o2")],
        },
    }
    return simulation_row("CR-1042", FINGERPRINT, **(values | changes))


def test_picked_reads_canonical_for_every_system_on_an_old_row() -> None:
    old = simulation_row()  # k = 3, canonical 0, no picks
    assert old.picks is None
    assert pick.picked(old) == {"code": 0, "plan": 0}
    assert pick.picked(simulation_row(canonical=2)) == {"code": 2, "plan": 2}
    assert pick.picked(simulation_row(canonical=None)) == {}
    assert pick.picked(simulation_row(cells=None)) == {}


def test_picked_reads_the_picks_once_stored() -> None:
    row = two_run_row()
    assert pick.picked(row) == {"code": 1, "plan": 0}
    assert pick.stored(row) == PICKS
    assert pick.picked(simulation_row(canonical=0, picks=[])) == {}  # picks win


def test_an_old_k3_row_still_renders_as_before() -> None:
    old = simulation_row()
    p = conformance.pinned(old)
    assert not isinstance(p, str)
    assert p.picks == {"code": 0, "plan": 0}
    assert p.code_hash() == runs()[0].code_hash  # what its contracts pinned
    out = simulation_out(old)
    assert (out.canonical, out.picks, out.evaluation, out.matrix) == (0, [], None, None)
    assert [(r.n, r.label, r.canonical, r.picked_for) for r in out.runs] == [
        (1, "Run 1", True, ["code", "plan"]),
        (2, "Run 2", False, []),
        (3, "Run 3", False, []),
    ]
    agreed = sum(c.agreement == "agreed" for c in matrix().cells)
    assert out.agreement_share == agreed / len(matrix().cells)
    assert {c.agreement for c in out.cells} <= {"agreed", "majority", "disagree"}
    assert {(s.by, s.in_combined) for s in out.scenarios} == {("run1", True)}
    assert out.flow is not None
    assert [c.check for c in out.runs[0].systems[0].checks] == [
        "cites", "ast", "execution", "draft",
    ]  # fmt: skip
    assert pick_view.contract_runs(old)[0].picked_for == ["code", "plan"]
    assert pick_view.contract_picks(old, {}) == []


def test_each_system_follows_its_own_picked_run() -> None:
    p = conformance.pinned(two_run_row())
    assert not isinstance(p, str)
    code, plan = p.logic("code"), p.logic("plan")
    assert code is not None
    assert plan is not None
    assert (code.to_be.code, plan.to_be.code) == (TO_BE_BY_RUN[1], TO_BE_BY_RUN[0])
    assert p.code_hash() == code_hash(
        {
            "code": {"as_is": AS_IS, "to_be": TO_BE_BY_RUN[1]},
            "plan": {"as_is": AS_IS, "to_be": TO_BE_BY_RUN[0]},
        }
    )
    assert p.run_of("code") is p.runs[1]
    assert flow.derive(p).nodes  # the flow reads each system's own run's traces


def test_pricing_reads_the_first_systems_picked_run() -> None:
    swept = [
        Swept(
            question="D9",
            option=option,
            run=k,
            scenario=scenario,
            system="code",
            outputs={"commission_cents": 100 * (k + 1) + bump},
        )
        for option, bump in (("a", 0), ("b", 50))
        for k in range(2)
        for scenario in ("S1", "S2", "S3")
    ]
    old = pricing.consequences(simulation_row(), "D9", swept)
    new = pricing.consequences(two_run_row(), "D9", swept)
    assert old is not None
    assert new is not None
    assert (old["a"].figure, new["a"].figure) == (100, 200)  # Run 1 vs Run 2
    assert new["b"].figure == 250


def test_the_picks_api_is_codes_from_the_stored_columns() -> None:
    asked = question(3, "reading.plan", None, "open")
    out = simulation_out(two_run_row(), questions=[asked])
    code, plan = out.picks
    assert (code.run, code.verdict, code.by, code.provisional_run) == (
        2, "clear", "evaluator", None,
    )  # fmt: skip
    assert (code.substance, code.total) == ({"1": 7, "2": 11.5}, {"1": 13, "2": 19.5})
    assert code.substance_max == 12  # logic, params, edge cases at 4 each
    assert code.higher_on == ["logic"]
    assert [(r.text, r.scenarios) for r in code.reasons] == [
        ("o1 b reads code", ["S3"]),
        ("o2 a reads code", ["S3"]),
    ]  # Run 2's side: b in order 1, a in order 2
    assert (plan.run, plan.provisional_run, plan.verdict) == (None, 1, "close_call")
    assert plan.question is not None
    assert (plan.question.label, plan.question.state, plan.question.answer_run) == (
        "D3", "open", None,
    )  # fmt: skip
    assert [r.picked_for for r in out.runs] == [["plan"], ["code"]]
    assert out.canonical is None


def test_the_evaluation_and_matrix_counts_come_from_code() -> None:
    out = simulation_out(two_run_row())
    ev = out.evaluation
    assert ev is not None
    assert (ev.state, ev.failed) == ("ok", None)
    code = next(s for s in ev.systems if s.system == "code")
    logic = code.sections[0]
    assert (logic.section, logic.pick, logic.order_flip) == ("logic", "2", False)
    assert (logic.runs["1"].scores, logic.runs["2"].scores) == ([1, 2], [4, 3])
    assert ev.overall is not None
    assert ev.overall.max == 4 * 6
    # S2 is a duplicate of S1, but the runs give them different outputs: it stays
    assert [(c.scenario, c.in_combined) for c in ev.coverage] == [
        ("S1", True),
        ("S2", True),
    ]
    assert all(s.in_combined for s in out.scenarios)
    assert out.matrix is not None
    assert (out.matrix.cells, out.matrix.differ, out.matrix.agree) == (6, 6, 0)
    assert (out.matrix.close_call_systems, out.matrix.single_systems) == (1, [])
    assert out.agreement_share == 0


def test_a_failed_evaluation_reads_failed_with_no_scores() -> None:
    failed = {"alias": "evaluator", "version": "0.4.0", "orders": [None, None]}
    out = simulation_out(two_run_row(evaluation=failed | {"failed": "schema_invalid"}))
    assert out.evaluation is not None
    assert (out.evaluation.state, out.evaluation.overall) == ("failed", None)
    assert out.evaluation.systems == []
    assert out.picks[0].higher_on == []  # nothing scored to be higher on


def test_whose_case_a_scenario_is_stored_never_read_from_its_id() -> None:
    accepted = Cases.model_validate(
        {
            "records": [{"id": "R2-01"}],
            "scenarios": [
                {
                    "id": "R2-01",
                    "kind": "boundary",
                    "title": "At the cap",
                    "record_id": "R2-01",
                    "exercises": [],
                }
            ],
        }
    )
    usual = StoredCases(accepted=accepted)  # Run 2 wrote the cases
    swapped = StoredCases(run=1, accepted=accepted)  # Run 2 wrote the frame
    assert pick_view.scenario_by("S1", "generated", None) == "run1"
    assert pick_view.scenario_by("R2-01", "generated", usual) == "run2"
    assert pick_view.scenario_by("S1", "generated", usual) == "run1"
    assert pick_view.scenario_by("R2-01", "generated", swapped) == "run1"
    assert pick_view.scenario_by("S1", "generated", swapped) == "run2"
    kept = "kept:" + "0" * 36
    assert pick_view.scenario_by("K-1a2b3c4d", kept, swapped) == "kept"


def test_every_run_reference_the_api_sends_is_one_based() -> None:
    row = two_run_row()
    stored = matrix().cells
    out = simulation_out(row)
    assert {c.picked for c in out.cells} == {1}  # stored 0: Run 1
    for api, raw in zip(out.cells, stored, strict=True):
        assert [d.run for d in api.dissent] == [d.run + 1 for d in raw.dissent]
    assert [r.n for r in out.runs] == [1, 2]
    code, plan = out.picks
    assert (code.run, plan.provisional_run) == (2, 1)  # stored 1 and 0
    assert [(r.label, r.model, r.picked_for) for r in pick_view.contract_runs(row)] == [
        ("Run 1", "workhorse", ["plan"]),
        ("Run 2", "workhorse", ["code"]),
    ]
    assert [p.run for p in pick_view.contract_picks(row, {})] == [2, None]


def test_an_answered_close_call_isnt_counted_and_a_left_out_one_is() -> None:
    answered = [PICKS[0], PICKS[1].model_copy(update={"by": "answer", "run": 1})]
    row = two_run_row(picks=[p.model_dump(mode="json") for p in answered])
    out = simulation_out(row)
    plan = out.picks[1]
    assert (plan.verdict, plan.run, plan.provisional_run) == ("close_call", 2, None)
    assert out.matrix is not None
    assert out.matrix.close_call_systems == 0
    left = [PICKS[0], PICKS[1].model_copy(update={"left_out": True})]
    out = simulation_out(two_run_row(picks=[p.model_dump(mode="json") for p in left]))
    plan = out.picks[1]
    assert (plan.left_out, plan.run, plan.provisional_run) == (True, None, 1)
    assert out.matrix is not None
    assert out.matrix.close_call_systems == 1


def test_a_split_cell_shows_its_own_systems_picked_run() -> None:
    shown = {
        (c.scenario, c.system): c for c in cells.cells(runs(), {"code": 1, "plan": 0})
    }
    assert shown["S3", "code"].to_be == {"commission_cents": 800_000}  # Run 2's
    assert shown["S3", "plan"].to_be == {"commission_cents": 640_000}  # the majority
