"""The risk rubric (PRD 03 §2, ADR 0004 §5): CR-1042 scores 5 x 3 = 15, High,
provisional; floors only raise; the same evidence gives the same level; an unmeasured
factor is never scored."""

from typing import get_args

from hypothesis import given
from hypothesis import strategies as st

from core.risk.rubric import (
    CODE_BOUNDS,
    LABELS,
    ChangeType,
    CodeEvidence,
    Evidence,
    Fact,
    assess,
    bounded,
    half_up,
    level_for,
)

CR_1042 = Evidence(
    change_type="logic_change",
    employee_pay=Fact(value=True, quote="commission"),
    financial_reporting=Fact(value=True, quote="Pay 8% commission"),
    open_answers=4,
)
facts = st.builds(Fact, value=st.booleans())
evidence = st.builds(
    Evidence,
    change_type=st.sampled_from(get_args(ChangeType.__value__)),
    employee_pay=facts,
    financial_reporting=facts,
    customer_visible=facts,
    sensitive_attribute=facts,
    open_answers=st.integers(0, 40),
    failed_reads=st.integers(0, 3),
    code=st.builds(
        CodeEvidence,
        systems=st.none() | st.integers(0, 9),
        churn_365d=st.none() | st.integers(0, 99),
        call_sites=st.none() | st.integers(0, 99),
        test_gap=st.none() | st.integers(0, 100),
        defect_history=st.none() | st.integers(0, 30),
        coordination=st.none() | st.integers(0, 9),
    ),
)
CR_1042_EXPLORED = CR_1042.model_copy(
    update={
        "open_answers": 0,
        "code": CodeEvidence(
            systems=1,
            churn_365d=14,
            call_sites=7,
            test_gap=50,
            defect_history=3,
            coordination=2,
        ),
    }
)
"""CR-1042 once every question is answered and its one repo explored."""


def test_cr_1042_is_high_and_provisional() -> None:
    risk = assess(CR_1042)
    assert (risk.impact, risk.likelihood, risk.score) == (5, 3, 15)
    assert (risk.level, risk.rank, risk.phase) == ("High", 4, "provisional")
    assert {f.floor for f in risk.floors} == {
        "change_type",
        "employee_pay",
        "financial_reporting",
    }
    assert "money" in risk.unmeasured
    assert "criticality" not in risk.unmeasured
    assert risk.drivers[0].factor == "criticality"
    assert risk.duration_estimate == "1-3 weeks"


def test_the_level_table() -> None:
    assert [level_for(s) for s in (1, 4, 5, 8, 9, 12, 15, 16, 20, 25)] == [
        "Very Low",
        "Very Low",
        "Low",
        "Low",
        "Medium",
        "Medium",
        "High",
        "High",
        "Very High",
        "Very High",
    ]


def test_open_answers_follow_the_default_bands() -> None:
    def score(count: int) -> int:
        return assess(CR_1042.model_copy(update={"open_answers": count})).likelihood

    assert [score(n) for n in (0, 1, 2, 3, 5, 6, 9, 10)] == [1, 2, 2, 3, 3, 4, 4, 5]


@given(evidence)
def test_floors_only_raise_and_the_same_evidence_gives_the_same_level(
    given_evidence: Evidence,
) -> None:
    risk = assess(given_evidence)
    assert risk == assess(given_evidence)
    assert LABELS.index(risk.level) >= LABELS.index(level_for(risk.score))
    for floor in risk.floors:
        assert LABELS.index(risk.level) >= LABELS.index(floor.at_least)
    assert risk.rank == LABELS.index(risk.level) + 1
    assert not set(risk.unmeasured) & {d.factor for d in risk.drivers}
    assert len(risk.drivers) <= 3
    assert risk.phase == "provisional"


def test_an_unknown_change_type_leaves_reversibility_unmeasured() -> None:
    risk = assess(Evidence(change_type="unknown", open_answers=0))
    assert "reversibility" in risk.unmeasured
    assert risk.floors == ()
    assert (risk.level, risk.duration_estimate) == ("Very Low", "unknown")


def test_a_failed_read_raises_one_step() -> None:
    plain = assess(Evidence(change_type="config_value", open_answers=0))
    raised = assess(
        Evidence(change_type="config_value", open_answers=0, failed_reads=1)
    )
    assert LABELS.index(raised.level) == LABELS.index(plain.level) + 1
    top = Evidence(change_type="platform_change", open_answers=0, failed_reads=2)
    assert assess(top).level == "Very High"


def test_sensitive_and_visible_facts() -> None:
    sensitive = Evidence(
        change_type="config_value",
        sensitive_attribute=Fact(value=True, quote="by age"),
        open_answers=0,
    )
    assert assess(sensitive).level == "High"
    visible = Evidence(
        change_type="config_value",
        customer_visible=Fact(value=True, quote="on the invoice"),
        open_answers=0,
    )
    assert assess(visible).impact == 3


def test_half_up() -> None:
    assert [half_up(n, 2) for n in (1, 2, 3, 5)] == [1, 1, 2, 3]


def test_cr_1042_explored_is_still_high() -> None:
    """ADR 0007 §4, conflict 7: the likelihood now averages five factors (complexity 4,
    open answers 1, test gap 3, defect history 3, coordination 2 → 13 / 5 → 3), so the
    score is 5 x 3 = 15 again, High, and still provisional on money and people."""
    risk = assess(CR_1042_EXPLORED)
    assert (risk.impact, risk.likelihood, risk.score) == (5, 3, 15)
    assert (risk.level, risk.phase) == ("High", "provisional")
    assert set(risk.unmeasured) == {"money", "people"}
    scores = {d.factor: d.score for d in risk.drivers}
    assert scores == {"criticality": 5, "complexity": 4, "test_gap": 3}


def test_each_code_bound_edge() -> None:
    for name, bounds in CODE_BOUNDS.items():
        edges = [bounded(b, bounds) for b in bounds]
        assert edges == [1, 2, 3, 4], name
        assert bounded(bounds[-1] + 1, bounds) == 5, name


def test_an_absent_code_fact_is_unmeasured_never_scored() -> None:
    bare = assess(CR_1042)
    for factor in (
        "systems",
        "complexity",
        "test_gap",
        "defect_history",
        "coordination",
    ):
        assert factor in bare.unmeasured
    zero = assess(
        CR_1042.model_copy(update={"code": CodeEvidence(defect_history=0, test_gap=0)})
    )
    assert "defect_history" not in zero.unmeasured
    assert "test_gap" not in zero.unmeasured
    assert "complexity" in zero.unmeasured


def test_complexity_takes_the_higher_of_churn_and_call_sites() -> None:
    """With open answers at 3, the likelihood is the half-up mean of 3 and complexity."""
    cases = (
        (CodeEvidence(churn_365d=30), 5),
        (CodeEvidence(call_sites=3), 2),
        (CodeEvidence(churn_365d=1, call_sites=30), 5),
        (CodeEvidence(churn_365d=24, call_sites=0), 4),
    )
    for code, complexity in cases:
        risk = assess(CR_1042.model_copy(update={"code": code}))
        assert "complexity" not in risk.unmeasured
        assert risk.likelihood == half_up(3 + complexity, 2), code


def test_an_unmeasured_factor_doesnt_raise_a_failed_read_does() -> None:
    unmeasured = assess(CR_1042_EXPLORED.model_copy(update={"code": CodeEvidence()}))
    failed = assess(CR_1042_EXPLORED.model_copy(update={"failed_reads": 1}))
    assert failed.rank == assess(CR_1042_EXPLORED).rank + 1
    assert unmeasured.level == "High"
