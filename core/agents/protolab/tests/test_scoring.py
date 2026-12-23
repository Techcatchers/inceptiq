"""ADR 0012 §12.4 to §12.6: the strict ``Cases`` and ``Evaluation`` schemas with the 0 to 4
rubric, and the two orders read in run terms by code (means, order flips, section
picks, totals, one order, failed)."""

from typing import Any

import pytest
from pydantic import ValidationError

from core.agents.protolab import scoring
from core.agents.protolab.case_schemas import MAX_CASE_RECORDS, Cases
from core.agents.protolab.eval_schemas import (
    MAX_REASON,
    RUBRIC,
    SECTIONS,
    Evaluation,
    StoredEvaluation,
    pick_for,
)


def _side(score: int, *reasons: str) -> dict[str, Any]:
    return {"score": score, "reasons": list(reasons) or ["fits the request"]}


def _eval(pairs: list[tuple[int, int]], overall: str = "a") -> dict[str, Any]:
    """One order: ``(a, b)`` per section, in ``SECTIONS`` order, on system ``erp``."""
    return {
        "systems": [
            {
                "system": "erp",
                "sections": [
                    {
                        "section": name,
                        "a": _side(a, f"a on {name}"),
                        "b": _side(b, f"b on {name}"),
                        "pick": pick_for(a, b),
                    }
                    for name, (a, b) in zip(SECTIONS, pairs, strict=False)
                ],
            }
        ],
        "coverage": [{"scenario": "S1", "verdict": "keep"}],
        "overall": {"pick": overall, "reasons": ["better overall"]},
    }


def _stored(
    *orders: dict[str, Any] | None, failed: str | None = None
) -> StoredEvaluation:
    return StoredEvaluation.model_validate(
        {
            "alias": "evaluator",
            "version": "0.4.0",
            "orders": list(orders),
            "failed": failed,
        }
    )


def test_the_rubric_has_five_levels_per_section() -> None:
    assert set(RUBRIC) == set(SECTIONS)
    assert all(len(levels) == 5 for levels in RUBRIC.values())


@pytest.mark.parametrize("score", [-1, 5])
def test_a_score_outside_zero_to_four_is_refused(score: int) -> None:
    with pytest.raises(ValidationError):
        Evaluation.model_validate(_eval([(score, 2)]))


def test_an_evaluation_is_strict() -> None:
    reply = _eval([(4, 2)])
    reply["winner"] = "a"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Evaluation.model_validate(reply)
    long = _eval([(4, 2)])
    long["systems"][0]["sections"][0]["a"]["reasons"] = ["Reads the credits " * 10]
    clipped = Evaluation.model_validate(long).systems[0].sections[0].a.reasons[0]
    assert len(clipped) <= MAX_REASON  # clipped at a word (0.6.1), never refused
    assert ("Reads the credits " * 10).startswith(clipped + " ")  # at a word
    long["systems"][0]["sections"][0]["a"]["reasons"] = [""]
    with pytest.raises(ValidationError):
        Evaluation.model_validate(long)


def test_cases_hold_records_and_scenarios_only_within_their_caps() -> None:
    ok = {
        "records": [{"id": "r1", "amount_cents": 100}],
        "scenarios": [
            {
                "id": "s1",
                "kind": "boundary",
                "title": "At the cap",
                "record_id": "r1",
                "exercises": ["cap_cents"],
            }
        ],
    }
    assert Cases.model_validate(ok).scenarios[0].sets == {}
    with pytest.raises(ValidationError, match="Extra inputs"):
        Cases.model_validate({**ok, "params": []})
    many = {"records": [{"id": f"r{i}"} for i in range(MAX_CASE_RECORDS + 1)]}
    with pytest.raises(ValidationError):
        Cases.model_validate({**ok, **many})


def test_pick_for_is_higher_then_both_at_three_else_tie() -> None:
    assert (pick_for(4, 2), pick_for(1, 3)) == ("a", "b")
    assert (pick_for(3, 3), pick_for(2.5, 2.5), pick_for(0, 0)) == (
        "both",
        "tie",
        "tie",
    )
    assert (pick_for(9, 9, sections=3), pick_for(8, 8, sections=3)) == ("both", "tie")


def test_two_orders_read_in_run_terms_with_their_mean() -> None:
    # order 1 shows Run 1 as a; order 2 shows Run 2 as a
    ev = _stored(_eval([(4, 2), (3, 3)]), _eval([(2, 3), (3, 3)], overall="b"))
    assert scoring.state(ev) == "ok"
    logic, params = scoring.systems(ev)["erp"]
    assert (logic.runs[0].scores, logic.runs[1].scores) == ([4, 3], [2, 2])
    assert (logic.runs[0].mean, logic.runs[1].mean, logic.pick) == (3.5, 2, "1")
    assert logic.runs[0].reasons == ["a on logic", "b on logic"]  # order 1's first
    assert (logic.order_flip, params.pick) == (False, "both")


def test_a_pick_that_flips_with_the_order_is_a_tie() -> None:
    # Run 1 higher in order 1 (4 vs 3), Run 2 higher in order 2 (a = Run 2: 4 vs 2)
    ev = _stored(_eval([(4, 3)]), _eval([(4, 2)]))
    (logic,) = scoring.systems(ev)["erp"]
    assert (logic.runs[0].mean, logic.runs[1].mean) == (3, 3.5)
    assert (logic.order_flip, logic.pick) == (True, "tie")


def test_one_order_is_scored_alone_and_none_is_failed() -> None:
    ev = _stored(None, _eval([(4, 1)]))
    assert scoring.state(ev) == "one_order"
    (logic,) = scoring.systems(ev)["erp"]
    assert (logic.runs[0].scores, logic.runs[1].scores, logic.pick) == ([1], [4], "2")
    failed = _stored(None, None, failed="schema_invalid")
    assert scoring.state(failed) == "failed"
    assert (scoring.systems(failed), scoring.totals(failed)) == ({}, None)


def test_totals_sum_every_section_and_tie_on_an_overall_flip() -> None:
    ev = _stored(_eval([(4, 2), (4, 4)]), _eval([(2, 4), (4, 4)], overall="b"))
    totals = scoring.totals(ev)
    assert totals is not None
    assert (totals.total, totals.max, totals.pick) == ((8, 6), 8, "1")
    flipped = scoring.totals(_stored(_eval([(4, 2)]), _eval([(4, 2)], overall="a")))
    assert flipped is not None
    assert flipped.pick == "tie"  # each order called its own a the winner


def test_means_map_both_orders_to_runs_and_a_flip_moves_no_margin() -> None:
    """Order 1 shows Run 1 as a, order 2 Run 2 as a: logic 4 then 2 for Run 1 is a
    mean of 3, against 2 then 4 for Run 2, also 3; params flips (Run 1 higher in
    order 1, Run 2 in order 2) and both runs take its overall mean."""
    one = _eval([(4, 2), (4, 1)])
    two = _eval([(4, 2), (3, 2)])  # a is Run 2 here
    (system,) = scoring.means(_stored(one, two)).values()
    assert system[0] == {"logic": 3.0, "params": 2.5}
    assert system[1] == {"logic": 3.0, "params": 2.5}
    unflipped = _eval([(4, 2), (4, 4)])
    (system,) = scoring.means(_stored(unflipped, _eval([(4, 2), (4, 4)]))).values()
    assert (system[0]["params"], system[1]["params"]) == (4.0, 4.0)
    assert [s.section for s in scoring.flips(_stored(one, two))] == ["logic", "params"]


def _covered(*marks: dict[str, Any]) -> dict[str, Any]:
    ev = _eval([(4, 4)], overall="both")
    ev["coverage"] = list(marks)
    return ev


def test_coverage_is_reconciled_by_scenario_across_both_orders() -> None:
    """IDs mean one scenario in either order: a duplicate only when both orders say
    so of the same scenario; else keep, with the keeping order's reasons."""
    dup = {"scenario": "S2", "verdict": "duplicate", "of": "S1", "reasons": ["same"]}
    keep = {"scenario": "S2", "verdict": "keep", "reasons": ["a new boundary"]}
    s1 = {"scenario": "S1", "verdict": "keep"}
    both = scoring.coverage(_stored(_covered(s1, dup), _covered(dup, s1)))
    assert [(c.scenario, c.verdict, c.of) for c in both] == [
        ("S1", "keep", None),
        ("S2", "duplicate", "S1"),
    ]
    split = scoring.coverage(_stored(_covered(s1, dup), _covered(s1, keep)))
    assert [(c.verdict, c.of, c.reasons) for c in split if c.scenario == "S2"] == [
        ("keep", None, ["a new boundary"])
    ]
    other = {**dup, "of": "S3"}
    moved = scoring.coverage(_stored(_covered(s1, dup), _covered(s1, other)))
    assert [c.verdict for c in moved if c.scenario == "S2"] == ["keep"]
    alone = scoring.coverage(_stored(_covered(s1, dup), None))
    assert [c.verdict for c in alone if c.scenario == "S2"] == ["duplicate"]
    assert scoring.coverage(_stored(None, None, failed="schema_invalid")) == []
