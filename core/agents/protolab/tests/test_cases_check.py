"""Run 2's cases against Run 1's skeleton (ADR 0012 §12.4): refused, renamed or
deduplicated by code, never by a model. Synthetic: the commission world."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from core.agents.protolab import cases_check
from core.agents.protolab.case_schemas import Cases
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import INPUTS, frame


def _cases(records: list[dict[str, Any]], scenarios: list[dict[str, Any]]) -> Cases:
    return Cases.model_validate({"records": records, "scenarios": scenarios})


def _scenario(sid: str, record: str, **changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": sid,
        "kind": "exception",
        "title": "Credits larger than the deal",
        "record_id": record,
        "exercises": ["D2"],
        "sets": {},
    }
    return base | changes


BIG_CREDIT = {"id": "X1", "amount_cents": 5_000_000, "credits_cents": 6_000_000}


def test_cases_that_fit_the_skeleton_are_accepted_and_renamed() -> None:
    cases = _cases([BIG_CREDIT], [_scenario("S1", "X1")])  # S1 is Run 1's too
    assert cases_check.problems(cases, frame(), INPUTS) == []
    merged, accepted, twins, repeats = cases_check.union(cases, frame())
    assert [r["id"] for r in accepted.records] == ["R2-01"]
    assert [(s.id, s.record_id) for s in accepted.scenarios] == [("R2-01", "R2-01")]
    assert (twins, repeats) == ([], [])
    assert [s.id for s in merged.scenarios] == ["S1", "S2", "S3", "R2-01"]
    Frame.model_validate(merged.model_dump())  # IDs unique, every record given


def test_an_empty_reply_adds_nothing_and_is_no_refusal() -> None:
    assert cases_check.problems(_cases([], []), frame(), INPUTS) == []


@pytest.mark.parametrize(
    "reply",
    [
        {"records": [], "scenarios": [], "params": []},  # a new param
        {"records": [], "scenarios": [], "record_query": None},
        {"records": [], "scenarios": [_scenario("A", "X1") | {"source": "x"}]},
    ],
)
def test_a_field_outside_the_schema_is_refused_by_the_schema(
    reply: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        Cases.model_validate(reply)


def test_shape_params_ids_boundaries_and_figures_are_refused() -> None:
    record = BIG_CREDIT | {"region": "EU"}  # rule 1: unknown field
    missing = {"id": "X2", "amount_cents": 1}  # rule 1: a missing field
    off = {"id": "X3", "amount_cents": 12_345, "credits_cents": 500}
    cases = _cases(
        [record, missing, off, BIG_CREDIT | {"id": "X2"}],
        [
            _scenario("A", "X1", exercises=["bonus_rate"]),  # rule 2: no such param
            _scenario("A", "X2"),  # rule 5: given twice
            _scenario("B", "X3", kind="boundary"),  # rule 3: on no param's value
            _scenario("C", "X1", title="Pay 9000 twice"),  # rule 4: figures
            _scenario("D", "DL-1"),  # rule 5: not one of its own records
            _scenario("E", "X1", exercises=["rate"]),  # a value with nothing to try
        ],
    )
    cases = cases.model_copy(
        update={"records": [*cases.records, BIG_CREDIT | {"id": "X9"}]}
    )  # named by no scenario
    found = cases_check.problems(cases, frame(), INPUTS)
    for expected in (
        "record X1: region isn't in the schema",
        "record X2: credits_cents is missing",
        "record id X2 is given more than once",
        "scenario id A is given more than once",
        "scenario A claims bonus_rate, which is no param, decision or question",
        "boundary scenario B",
        "scenario C's title: 9000 isn't a param",
        "scenario C's title: remove the number word 'twice'",
        "scenario D names record DL-1: name one of your own records",
        "scenario E claims rate: claim only a param with options",
        "record X9 is named by no scenario",
    ):
        assert any(p.startswith(expected) for p in found), (expected, found)


def test_a_boundary_on_the_skeletons_param_is_accepted() -> None:
    on = {"id": "X4", "amount_cents": 8, "credits_cents": 0}  # 0.08 in cents
    cases = _cases([on], [_scenario("B", "X4", kind="boundary", exercises=[])])
    assert cases_check.problems(cases, frame(), INPUTS) == []


def test_a_proposed_field_is_set_only_through_sets() -> None:
    proposed = frame().model_dump()
    proposed["record_schema"]["fields"].append(
        {"name": "region", "type": "str", "proposed": "deals.region"}
    )
    skeleton = Frame.model_validate(proposed)
    cases = _cases([BIG_CREDIT | {"region": "EU"}], [_scenario("A", "X1")])
    found = cases_check.problems(cases, skeleton, INPUTS)
    assert "record X1: region is proposed: set it in a scenario's sets" in found


def test_a_row_id_is_refused() -> None:
    cases = _cases([BIG_CREDIT | {"id": "row:S1"}], [_scenario("A", "row:S1")])
    found = cases_check.problems(cases, frame(), INPUTS)
    assert any("an id starting 'row:' is code's" in p for p in found)


def test_duplicates_of_the_union_are_dropped_and_their_scenarios_follow() -> None:
    twin = {"id": "Y1", "amount_cents": 22_500_000, "credits_cents": 0}  # = DL-1
    again = {"id": "Y2", "amount_cents": "22500000", "credits_cents": 0}  # same value
    cases = _cases(
        [twin, BIG_CREDIT, BIG_CREDIT | {"id": "Y3"}],
        [
            _scenario("A", "Y1", exercises=[]),  # = S1 and S3: DL-1, no sets
            _scenario("B", "X1"),
            _scenario("C", "Y3"),  # X1's twin: the same case as B
        ],
    )
    merged, accepted, twins, repeats = cases_check.union(cases, frame())
    assert [r["id"] for r in accepted.records] == ["R2-02"]
    assert [s.id for s in accepted.scenarios] == ["R2-02"]
    assert (twins, repeats) == (["R2-01", "R2-03"], ["R2-01", "R2-03"])
    assert sum(r.get("amount_cents") == 22_500_000 for r in merged.records) == 1
    by_value = cases_check.union(_cases([again], [_scenario("A", "Y2")]), frame())
    assert by_value[2] == ["R2-01"]  # "22500000" is DL-1's figure: the same by value


def test_a_kept_records_twin_is_dropped_with_the_case_it_repeats() -> None:
    """A kept record (``K-``, as ``core.cr.kept.with_kept`` adds it, with its own
    scenario claiming nothing) is in the union like any other."""
    base = frame().model_dump()
    kept = {"id": "K-aaaaaaaa", "amount_cents": 7_000_000, "credits_cents": 1_000_000}
    scenario: dict[str, Any] = {
        "id": "K-aaaaaaaa",
        "kind": "normal",
        "title": "A deal a person kept",
        "record_id": "K-aaaaaaaa",
        "exercises": [],
    }
    with_kept = frame(
        records=[*base["records"], kept], scenarios=[*base["scenarios"], scenario]
    )
    twin = {"id": "T1", "amount_cents": 7_000_000, "credits_cents": 1_000_000}
    cases = _cases([twin], [_scenario("A", "T1")])
    assert cases_check.problems(cases, with_kept, INPUTS) == []
    merged, accepted, twins, repeats = cases_check.union(cases, with_kept)
    # the same record with no sets is the kept scenario's own inputs: nothing added
    assert (accepted.records, accepted.scenarios) == ([], [])
    assert (twins, repeats) == (["R2-01"], ["R2-01"])
    assert merged.records == with_kept.records
    assert merged.scenarios == with_kept.scenarios


def test_renaming_skips_an_id_the_frame_already_holds() -> None:
    taken = frame(
        records=[
            *frame().model_dump()["records"],
            {"id": "R2-01", "amount_cents": 1, "credits_cents": 0},
        ]
    )
    merged, accepted, _, _ = cases_check.union(
        _cases([BIG_CREDIT], [_scenario("A", "X1")]), taken
    )
    assert accepted.records[0]["id"] == "R2-02"
    Frame.model_validate(merged.model_dump())


amounts = st.integers(min_value=0, max_value=10**9)


@given(
    st.lists(st.tuples(amounts, amounts), max_size=20),
    st.lists(st.integers(min_value=0, max_value=19), max_size=20),
)
def test_the_union_always_validates_with_unique_ids(
    values: list[tuple[int, int]], picks: list[int]
) -> None:
    records = [
        {"id": f"m{i}", "amount_cents": a, "credits_cents": c}
        for i, (a, c) in enumerate(values)
    ]
    every = [_scenario(f"e{i}", f"m{i}", exercises=[]) for i in range(len(records))]
    scenarios = every + [
        _scenario(f"s{n}", f"m{p % len(records)}", exercises=[])
        for n, p in enumerate(picks)
        if records
    ]  # every record named once at least
    cases = _cases(records, scenarios[:20])
    assert cases_check.problems(cases, frame(), INPUTS) == []
    merged, accepted, twins, repeats = cases_check.union(cases, frame())
    Frame.model_validate(merged.model_dump())  # unique IDs; every record exists
    assert len(accepted.records) + len(twins) == len(records)
    assert len(accepted.scenarios) + len(repeats) == len(cases.scenarios)
    assert all(str(r["id"]).startswith("R2-") for r in accepted.records)
