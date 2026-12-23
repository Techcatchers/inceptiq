"""ADR 0012 §12.7: the pick by code. A material difference (more than a unit, or 0.5%,
whichever is larger), substance, the four verdicts at ``CLOSE_MARGIN``'s boundary,
code's choice when the evaluator fails, drafts from the other run only on equal to-be's,
coverage duplicates in Combined, and ``picked`` with its ``canonical`` fallback."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.agents.protolab import pick
from core.agents.protolab.pick import CLOSE_MARGIN, Candidate, Pick
from core.agents.protolab.schemas import Execution, Outputs, OutputSpec, Run, RunCell

CENTS = OutputSpec(name="pay", type="int", unit="USD cents")
RATE = OutputSpec(name="rate", type="decimal")
TIER = OutputSpec(name="tier", type="enum")
HASH = "0" * 64
BOTH = [Candidate(run=0, passed=True), Candidate(run=1, passed=True)]


def _means(
    logic: float, params: float, edge: float, rest: float = 4
) -> dict[str, float]:
    return {
        "logic": logic,
        "params": params,
        "edge_cases": edge,
        "explanation": rest,
        "draft": rest,
    }


def _run(cells: dict[str, Outputs], system: str = "erp") -> Run:
    return Run(
        model="workhorse",
        ok=True,
        code_hash=HASH,
        logic=[],
        cells=[
            RunCell(
                scenario=s,
                system=system,
                as_is=Execution(outputs={"pay": 1}),
                to_be=Execution(outputs=out),
            )
            for s, out in cells.items()
        ],
    )


@pytest.mark.parametrize(
    ("a", "b", "differ"),
    [
        (100, 101, False),  # a cent of rounding is not a question
        (100, 102, True),  # two cents on a small figure is
        (995_000, 1_000_000, False),  # exactly 0.5% of the larger: not more
        (995_000, 1_000_001, True),  # just past 0.5%
        (0, 0, False),
        (0, 2, True),
        ("1800000", 1_800_000, False),  # numeric text compares by value
    ],
)
def test_an_integer_output_differs_past_a_unit_or_half_a_percent(
    a: int | str, b: int, differ: bool
) -> None:
    assert pick.differs(a, b, CENTS) is differ
    assert pick.differs(b, a, CENTS) is differ


@pytest.mark.parametrize(
    "spec",
    [
        OutputSpec(name="days", type="int", unit="days"),
        OutputSpec(name="count", type="int"),
        OutputSpec(name="flag", type="int", unit="flag"),
        OutputSpec(name="pay", type="int", unit="cents"),  # no currency: not money
    ],
)
def test_any_other_integer_differs_on_one_step(spec: OutputSpec) -> None:
    assert pick.differs(30, 31, spec)  # a day off a boundary is a question
    assert pick.differs(1_000_000, 1_000_001, spec)  # no 0.5% share either
    assert not pick.differs(30, "30", spec)


def test_the_cent_floor_is_money_alone() -> None:
    euros = OutputSpec(name="pay", type="int", unit="EUR cents")
    assert not pick.differs(100, 101, euros)
    assert pick.differs(100, 102, euros)


def test_a_decimal_has_no_unit_floor_only_the_share() -> None:
    assert not pick.differs(0.08, 0.0804, RATE)  # 0.0004 <= 0.5% of 0.0804
    assert pick.differs(0.08, 0.0805, RATE)
    assert pick.differs(0.0, 0.0001, RATE)  # no unit: any difference from zero


def test_any_other_output_differs_on_any_difference() -> None:
    assert pick.differs("gold", "silver", TIER)
    assert not pick.differs("gold", "gold", TIER)
    assert pick.differs(None, 5, CENTS)  # a number against nothing


@given(st.integers(-(10**12), 10**12), st.integers(-1, 1))
def test_a_cent_never_differs_materially(value: int, step: int) -> None:
    assert not pick.differs(value, value + step, CENTS)


@given(st.integers(-(10**9), 10**9), st.integers(-(10**9), 10**9))
def test_differs_is_symmetric(a: int, b: int) -> None:
    assert pick.differs(a, b, CENTS) is pick.differs(b, a, CENTS)


def test_outputs_differ_names_the_outputs_and_a_missing_side_differs_everywhere() -> (
    None
):
    specs = [CENTS, TIER]
    assert pick.outputs_differ(
        {"pay": 100, "tier": "a"}, {"pay": 200, "tier": "a"}, specs
    ) == ["pay"]
    assert pick.outputs_differ(None, {"pay": 1, "tier": "a"}, specs) == ["pay", "tier"]
    assert pick.outputs_differ(None, None, specs) == []


def test_differing_lists_each_scenario_both_runs_ran() -> None:
    one = _run({"S1": {"pay": 100}, "S2": {"pay": 500}, "S3": {"pay": 1}})
    two = _run({"S1": {"pay": 101}, "S2": {"pay": 900}})
    assert pick.differing(one, two, "erp", [CENTS]) == {"S2": ["pay"]}
    assert pick.differing(one, two, "plan", [CENTS]) == {}


def test_substance_is_logic_params_and_edge_cases() -> None:
    assert pick.substance(_means(4, 3, 2, rest=0)) == 9


def test_one_passing_run_stands_alone() -> None:
    lone = [Candidate(run=0, passed=False), Candidate(run=1, passed=True)]
    found = pick.choose("erp", lone, differ=True, scores=None)
    assert found == Pick(system="erp", run=1, verdict="single", by="single")
    gone = [Candidate(run=0, passed=False), Candidate(run=1, passed=False)]
    assert pick.choose("erp", gone, differ=False, scores=None) is None


def test_agreeing_figures_take_the_higher_total() -> None:
    scores = [_means(4, 4, 4, rest=2), _means(4, 4, 4, rest=4)]
    found = pick.choose("erp", BOTH, differ=False, scores=scores)
    assert found is not None
    assert (found.verdict, found.run, found.by) == ("agree", 1, "evaluator")
    assert (found.substance, found.total) == ([12, 12], [16, 20])


def test_a_tied_total_on_agreeing_figures_is_codes_choice() -> None:
    ranked = [
        Candidate(run=0, passed=True, checks_passed=6),
        Candidate(run=1, passed=True, checks_passed=7),
    ]
    scores = [_means(4, 4, 4), _means(4, 4, 4)]
    found = pick.choose("erp", ranked, differ=False, scores=scores)
    assert found is not None
    assert (found.verdict, found.run, found.by) == ("agree", 1, "code")


@pytest.mark.parametrize(
    ("one", "two", "verdict", "run"),
    [
        (_means(4, 4, 4), _means(4, 3, 2), "clear", 0),  # margin 3
        (_means(4, 4, 2.5), _means(4, 3, 1), "clear", 0),  # margin 2.5
        (_means(4, 4, 4), _means(4, 4, 2), "close_call", 0),  # margin exactly 2
        (_means(3, 3, 3), _means(4, 3, 3), "close_call", 1),  # margin 1, Run 2 higher
        (_means(3, 3, 3), _means(3, 3, 3), "close_call", 0),  # a tie: Run 1
        (_means(1, 1, 1, rest=4), _means(4, 4, 4, rest=0), "clear", 1),
    ],
)
def test_differing_figures_go_by_substance_at_the_close_margin(
    one: dict[str, float], two: dict[str, float], verdict: str, run: int
) -> None:
    assert CLOSE_MARGIN == 2
    found = pick.choose("erp", BOTH, differ=True, scores=[one, two])
    assert found is not None
    assert (found.verdict, found.run, found.by) == (verdict, run, "evaluator")


def test_explanation_and_draft_never_decide_a_figure() -> None:
    better_words = [_means(3, 3, 3, rest=0), _means(3, 3, 3, rest=4)]
    found = pick.choose("erp", BOTH, differ=True, scores=better_words)
    assert found is not None
    assert (found.verdict, found.run) == ("close_call", 0)  # substance ties: Run 1


def test_no_evaluation_makes_a_difference_a_close_call_never_a_pick() -> None:
    ranked = [
        Candidate(run=0, passed=True, checks_passed=5, first_refused=1),
        Candidate(run=1, passed=True, checks_passed=5, first_refused=0),
    ]
    differ = pick.choose("erp", ranked, differ=True, scores=None)
    assert differ is not None
    assert (differ.verdict, differ.run, differ.by) == ("close_call", 1, "code")
    assert differ.substance is None
    agree = pick.choose("erp", ranked, differ=False, scores=None)
    assert agree is not None
    assert (agree.verdict, agree.run, agree.by) == ("agree", 1, "code")


def test_codes_choice_is_more_checks_then_fewer_refusals_then_run_one() -> None:
    assert pick.code_choice(BOTH) == 0
    assert pick.code_choice([Candidate(0, True, 6, 0), Candidate(1, True, 7, 3)]) == 1
    assert pick.code_choice([Candidate(0, True, 7, 2), Candidate(1, True, 7, 1)]) == 1


def test_the_other_runs_draft_only_on_equal_to_bes_and_a_higher_score() -> None:
    clear = Pick(system="erp", run=0, verdict="clear", by="evaluator")
    assert pick.draft_run(clear, to_be_equal=True, drafts=[2, 4]) == 1
    assert pick.draft_run(clear, to_be_equal=False, drafts=[2, 4]) == 0
    assert pick.draft_run(clear, to_be_equal=True, drafts=[4, 4]) == 0
    assert pick.draft_run(clear, to_be_equal=True, drafts=None) == 0
    alone = Pick(system="erp", run=1, verdict="single", by="single")
    assert pick.draft_run(alone, to_be_equal=True, drafts=[4, 0]) == 1


def test_same_to_be_has_no_tolerance() -> None:
    one = _run({"S1": {"pay": 100}})
    assert pick.same_to_be(one, _run({"S1": {"pay": 100}}), "erp")
    assert not pick.same_to_be(one, _run({"S1": {"pay": 101}}), "erp")  # a cent
    assert not pick.same_to_be(one, _run({"S2": {"pay": 100}}), "erp")


def test_a_duplicate_leaves_combined_only_when_no_run_splits_it() -> None:
    one = _run({"S1": {"pay": 100}, "R2-01": {"pay": 100}})
    two = _run({"S1": {"pay": 300}, "R2-01": {"pay": 300}})
    assert not pick.in_combined("R2-01", "S1", [one, two], [CENTS])
    split = _run({"S1": {"pay": 300}, "R2-01": {"pay": 900}})
    assert pick.in_combined("R2-01", "S1", [one, split], [CENTS])
    assert pick.in_combined("R2-01", None, [one, two], [CENTS])
    assert pick.in_combined("R2-01", "S9", [one, two], [CENTS])  # no twin: shown


def test_only_a_close_call_nobody_answered_is_left_out() -> None:
    left = Pick(
        system="erp", run=0, verdict="close_call", by="evaluator", left_out=True
    )
    assert left.left_out
    with pytest.raises(ValueError, match="left out"):
        Pick(system="erp", run=0, verdict="close_call", by="answer", left_out=True)
    with pytest.raises(ValueError, match="left out"):
        Pick(system="erp", run=0, verdict="clear", by="evaluator", left_out=True)


def test_a_pick_is_strict() -> None:
    with pytest.raises(ValueError, match="Extra inputs"):
        Pick.model_validate(
            {"system": "erp", "run": 0, "verdict": "agree", "by": "code", "votes": 3}
        )
    with pytest.raises(ValueError, match="verdict"):
        Pick.model_validate(
            {"system": "erp", "run": 0, "verdict": "majority", "by": "code"}
        )
    assert Decimal("0.005") == pick.MATERIAL_REL


def test_two_run_cells_show_the_picked_run_and_mark_each_case() -> None:
    """§12.9: agree, differ (the other run beside it), close call while nobody
    answered, single with one passing run; never votes, never a mixed cell."""
    one = _run({"S1": {"pay": 100}, "S2": {"pay": 100}, "S3": {"pay": 500}})
    two = _run({"S1": {"pay": 101}, "S2": {"pay": 300}, "S3": {"pay": 500}})
    open_call = Pick(system="erp", run=1, verdict="close_call", by="code")
    marks = {c.scenario: c for c in pick.cells([one, two], [open_call], [CENTS])}
    assert {s: c.agreement for s, c in marks.items()} == {
        "S1": "agree",  # a cent of rounding
        "S2": "close_call",
        "S3": "agree",
    }
    assert (marks["S2"].to_be, marks["S2"].picked, marks["S2"].votes) == (
        {"pay": 300},
        1,
        None,
    )
    assert [(d.run, d.to_be) for d in marks["S2"].dissent] == [(0, {"pay": 100})]
    assert marks["S3"].dissent == []  # the same figures: nothing beside it
    # the output that differs, for the screens; a cent of rounding isn't one
    assert {s: c.differs for s, c in marks.items()} == {
        "S1": [],
        "S2": ["pay"],
        "S3": [],
    }
    answered = open_call.model_copy(update={"by": "answer"})
    (s2,) = [
        c for c in pick.cells([one, two], [answered], [CENTS]) if c.scenario == "S2"
    ]
    assert s2.agreement == "differ"
    alone = Pick(system="erp", run=0, verdict="single", by="single")
    assert {c.agreement for c in pick.cells([one, two], [alone], [CENTS])} == {"single"}
    nobody = pick.cells([one, two], [], [CENTS])  # no run passed: nothing shown
    assert {(c.agreement, c.picked, c.to_be) for c in nobody} == {
        ("single", None, None)
    }
