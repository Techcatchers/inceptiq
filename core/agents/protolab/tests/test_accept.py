"""ADR 0012 §3: code accepts a frame or a logic only when every check holds. Each test
breaks one thing in the world's passing frame or logic and reads the refusal."""

import ast
from dataclasses import replace
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.agents.protolab.accept import (
    MAX_SHAPE,
    frame_problems,
    logic_problems,
    reads,
    trace_problems,
)
from core.agents.protolab.schemas import FromDecision, Param
from core.agents.protolab.tests.world import (
    AS_IS,
    INPUTS,
    REF,
    SYSTEM,
    frame,
    frame_dict,
    logic,
)


def lint(code: str, entry: str) -> list[str]:
    """A stand-in for ``core.sandbox.check``: refuses a literal 2 (and parses)."""
    del entry
    tree = ast.parse(code)
    return [
        "numeric literal 2"
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and n.value == 2
    ]


def params(**replaced: Any) -> list[dict[str, Any]]:
    found = frame_dict()["params"]
    return [replaced.get(p["name"], p) for p in found]


def boundary(
    scenario: str,
    record: str,
    on: str = "rate 0.08, current_rate 0.06, credit_basis net",
) -> str:
    """Check 3's refusal, naming the params a boundary can sit on (0.3.1)."""
    return (
        f"boundary scenario {scenario}: no field of record {record} equals a param's"
        " value (a number may be one unit off, a date or a word never); boundary"
        f" params: {on}. Put a field exactly on one, or make this scenario normal or"
        " exception and add a boundary scenario on the exact value"
    )


def test_the_world_passes() -> None:
    assert frame_problems(frame(), INPUTS) == []
    assert logic_problems(logic(), SYSTEM, frame(), INPUTS, lint) == []


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        ({"cites": ["nowhere.py#f"]}, "cite nowhere.py#f wasn't sent"),
        (
            {"params": params(current_rate={"name": "current_rate", "value": 0.07,
                                            "source": {"cite": REF, "lines": [12]}})},
            "0.07 isn't in",
        ),
        (
            {"params": params(current_rate={"name": "current_rate", "value": 0.06,
                                            "source": {"cite": REF, "lines": [99]}})},
            "lines [99] wasn't sent",
        ),
        (
            {"params": params(rate={"name": "rate", "value": 0.08,
                                    "source": {"request": "eight percent"}})},
            "its request quote wasn't sent",
        ),
        (
            {"params": params(rate={"name": "rate", "value": 0.09,
                                    "source": {"assumed": [0.08, 0.1]}})},
            "must be one of its alternatives",
        ),
        ({"statement": "Pay 9% on closed deals."}, "statement: 9"),
        (
            {"records": [{"id": "DL-1", "amount_cents": "a lot", "credits_cents": 0},
                         {"id": "DL-3", "amount_cents": 1, "credits_cents": 0}]},
            "amount_cents isn't a valid int",
        ),
        (
            {"records": [{"id": "DL-1", "amount_cents": 1},
                         {"id": "DL-3", "amount_cents": 1, "credits_cents": 0}]},
            "credits_cents is missing",
        ),
        (
            {"outputs": [{"name": "commission", "type": "decimal", "unit": "USD"}]},
            "output commission is money",
        ),
    ],
)  # fmt: skip
def test_each_frame_check_refuses(change: dict[str, Any], refusal: str) -> None:
    problems = frame_problems(frame(**change), INPUTS)
    assert any(refusal in p for p in problems), problems


def test_a_claim_names_a_param_a_decision_or_a_question() -> None:
    scenarios = frame_dict()["scenarios"]
    scenarios[0] = scenarios[0] | {"exercises": ["D9"]}
    problems = frame_problems(frame(scenarios=scenarios), INPUTS)
    assert problems == [
        "scenario S1 claims D9, which is no param, decision or question"
    ]


def test_a_boundary_sits_on_a_param_or_one_unit_off() -> None:
    scenarios = frame_dict()["scenarios"]
    scenarios[1] = scenarios[1] | {"kind": "boundary"}  # DL-3: 10,000,000 and 2,000,000
    problems = frame_problems(frame(scenarios=scenarios), INPUTS)
    assert problems == [boundary("S2", "DL-3")]
    records = frame_dict()["records"]
    records[1] = records[1] | {"credits_cents": 1}  # one unit off 0.08 (cents)
    assert frame_problems(frame(scenarios=scenarios, records=records), INPUTS) == []


def test_a_boundary_sits_on_a_word_or_flag_param() -> None:
    """CR-1048: params that are all words had no figure to sit on, so every frame
    was refused though its record carried ``period_status: next``."""
    fields = [
        {"name": "period_status", "type": "enum", "values": ["current", "next"]},
        {"name": "restated", "type": "bool"},
    ]
    words = [
        *params(),
        {"name": "effective_from", "value": "next", "source": {"request": "next"}},
        {"name": "restate", "value": False, "source": {"request": "going forward"}},
    ]
    scenarios = frame_dict()["scenarios"]
    scenarios[1] = scenarios[1] | {"kind": "boundary"}

    def problems(**row: Any) -> list[str]:
        records = frame_dict()["records"]
        records[1] = {"id": "DL-3", **row}
        built = frame(
            record_schema={"entity": "period", "fields": fields},
            params=words,
            scenarios=scenarios,
            records=records,
        )
        return [p for p in frame_problems(built, INPUTS) if p.startswith("boundary")]

    assert problems(period_status="Next", restated=True) == []
    assert problems(period_status="current", restated=True) == [
        boundary(
            "S2",
            "DL-3",
            "rate 0.08, current_rate 0.06, credit_basis net, effective_from next,"
            " restate false",
        )
    ]
    assert problems(period_status="current", restated=False) == []


def test_a_day_before_boundary_is_refused_naming_the_params() -> None:
    """0.3.1: ``commission-cr1042``'s frame was refused twice for a boundary scenario
    the day before the cutover. A date sits on a param only when equal."""
    fields = [{"name": "closed_on", "type": "date"}]
    dated = [
        {
            "name": "cutover_date",
            "value": "2026-01-01",
            "source": {"request": "2026-01-01"},
        },
        {"name": "threshold_cents", "value": 50000, "source": {"request": "50000"}},
    ]
    scenarios = frame_dict()["scenarios"]
    scenarios[1] = scenarios[1] | {"kind": "boundary"}

    def problems(closed_on: str) -> list[str]:
        records = frame_dict()["records"]
        records[1] = {"id": "DL-3", "closed_on": closed_on}
        built = frame(
            record_schema={"entity": "deal", "fields": fields},
            params=dated,
            scenarios=scenarios,
            records=records,
        )
        return [p for p in frame_problems(built, INPUTS) if p.startswith("boundary")]

    assert problems("2025-12-31") == [
        boundary("S2", "DL-3", "cutover_date 2026-01-01, threshold_cents 50000")
    ]
    assert problems("2026-01-01") == []


def test_a_frame_renaming_a_bound_param_is_refused() -> None:
    bound = Param(name="credits_basis", value="net", source=FromDecision(decision="D1"))
    inputs = replace(INPUTS, bound=(bound,))
    renamed = [
        *params(),
        {"name": "credit_rule", "value": "net", "source": {"decision": "D1"}},
    ]
    problems = frame_problems(frame(params=renamed), inputs)
    assert any("bound param credits_basis (D1) is missing" in p for p in problems)
    reassumed = [
        *params(),
        {
            "name": "credits_basis",
            "value": "net",
            "source": {"assumed": ["net", "gross"]},
        },
    ]
    problems = frame_problems(frame(params=reassumed), inputs)
    assert any("must keep value 'net' and decision D1" in p for p in problems)


def test_kept_records_needn_t_come_back() -> None:
    """Code adds kept records after the frame (``core.cr.kept.with_kept``)."""
    kept = {"id": "K-1", "amount_cents": 5, "credits_cents": 0}
    assert frame_problems(frame(), replace(INPUTS, kept=(kept,))) == []


def test_the_logic_checks_refuse() -> None:
    bad_cite = logic(as_is={"code": AS_IS, "cites": [{"ref": REF, "lines": [40]}]})
    assert any(
        "weren't sent" in p
        for p in logic_problems(bad_cite, SYSTEM, frame(), INPUTS, lint)
    )
    literal = logic(to_be="def run(record, params):\n    return 2\n")
    assert "to_be: numeric literal 2" in logic_problems(
        literal, SYSTEM, frame(), INPUTS, lint
    )
    other = logic(system="code:elsewhere")
    assert logic_problems(other, SYSTEM, frame(), INPUTS, lint)[0].startswith(
        "system must be"
    )
    said = logic(after=[{"text": "Pays 9% from now on", "decisions": ["D7"]}])
    problems = logic_problems(said, SYSTEM, frame(), INPUTS, lint)
    assert any("line 2: 9" in p for p in problems)
    assert "decision D7 wasn't sent" in problems
    draft = logic(draft={"kind": "code", "target_ref": REF, "text": "- a\n+ b"})
    assert logic_problems(draft, SYSTEM, frame(), INPUTS, lint) == []  # check 6's
    why = logic(change={"needed": True, "why": "Pay double on big deals"})
    assert (
        "change's why: remove the number word 'double', or write the value as a param"
        " shows it"
    ) in logic_problems(why, SYSTEM, frame(), INPUTS, lint)
    halved = logic(after=[{"text": "Pays half on credits", "decisions": []}])
    assert (
        "line 2: remove the number word 'half', or write the value as a param shows it"
        in logic_problems(halved, SYSTEM, frame(), INPUTS, lint)
    )  # 0.3.1: plan-formula-only's runs were refused for half and zero


def test_as_is_never_reads_a_proposed_field() -> None:
    fields = [*frame_dict()["record_schema"]["fields"],
              {"name": "tier", "type": "str", "proposed": "deal_tier.tier"}]  # fmt: skip
    proposed = {"database": {
        "tables": [{"name": "deal_tier", "why": "Tiers are new"}],
        "columns": [{"table": "deal_tier", "name": "tier", "type": "text", "why": "The tier"}],
    }}  # fmt: skip
    framed = frame(
        record_schema={"entity": "deal", "fields": fields}, proposed=proposed
    )
    peeking = AS_IS.replace(
        "record['amount_cents']\n",
        "record['amount_cents']\n    record.get('tier')\n",
        1,
    )
    assert reads(peeking, framed) == {"deal_tier.tier"}
    problems = logic_problems(
        logic(as_is={"code": peeking, "cites": []}), SYSTEM, framed, INPUTS, lint
    )
    assert "as_is reads proposed deal_tier.tier: today's logic can't see it" in problems


def test_a_trace_holds_only_when_every_node_and_use_resolves() -> None:
    nodes, names = {REF, "amount_cents", "commission_cents"}, {"amount_cents", "rate"}
    good = [
        {"step": 1, "label": "Amount", "node": "amount_cents", "value": 5, "uses": ["amount_cents"]},
        {"step": 2, "label": "Pay", "node": "commission_cents", "value": 1, "uses": [1, "rate"]},
    ]  # fmt: skip
    assert trace_problems(good, nodes=nodes, names=names, allowed=set()) == []
    bad = [
        {"step": 1, "label": "Pay 8 now", "node": "secret.py#x", "value": 1, "uses": [1, "zz"]},
    ]  # fmt: skip
    problems = trace_problems(bad, nodes=nodes, names=names, allowed=set())
    assert problems == [  # never quoting the trace: it goes back to a model
        "step 1: its node wasn't sent or declared",
        "step 1: a use names no earlier step, field or param",
        "step 1's label states a figure: keep values in value",
    ]
    assert not any("secret" in p or "zz" in p or "8" in p for p in problems)
    assert trace_problems("dropped", nodes=nodes, names=names, allowed=set()) != []
    renumbered = [good[1] | {"step": 1}]
    assert trace_problems(renumbered, nodes=nodes, names=names, allowed=set()) == [
        "step 1: a use names no earlier step, field or param"
    ]


# A canary built at runtime, so the secret scanner never takes it for a real key.
_SECRET = "-".join(["canary", "never", "quoted", "7d6c"])
_OK: dict[str, object] = {
    "step": 1,
    "label": "Amount",
    "node": "amount_cents",
    "value": 5,
    "uses": [],
}


def _shape(trace: object) -> list[str]:
    return trace_problems(trace, nodes={"amount_cents"}, names=set(), allowed=set())


@pytest.mark.parametrize(
    ("trace", "line"),
    [
        ({"steps": [_SECRET]}, "the trace isn't a list: return a list of"),
        (None, "the trace isn't a list"),
        ([_OK, _OK | {"step": 2, "value": [_SECRET, 2]}], "step 2's value must be a"
         " number, text, true/false or empty, not a list or object: trace a list as"
         " its length or its first item"),
        ([_OK | {"value": {"k": _SECRET}}], "step 1's value must be a number"),
        ([{k: v for k, v in _OK.items() if k != "node"}], "step 1 has no `node`"),
        ([_OK | {"label": ""}], "step 1's label is empty"),
        ([_OK | {_SECRET: 1}], "step 1 has a field beyond {step, label, node,"
         " value, uses}"),
        ([_SECRET], "step 1 isn't an object {step, label, node, value, uses}"),
        ([_OK | {"step": _SECRET}], "step 1's step must be its number"),
        ([_OK | {"uses": [[_SECRET]]}], "step 1's uses must be a list of earlier"),
        ([_OK | {"node": 7}], "step 1's node must be text"),
    ],
)  # fmt: skip
def test_a_misshapen_trace_says_what_to_fix_without_its_values(
    trace: object, line: str
) -> None:
    """SIM-0026: one generic line let the retry fail the same way. Each line
    comes from the error's location and type; the trace is sandbox output, so a
    secret-looking value (or key) in it never reaches the problems."""
    problems = _shape(trace)
    assert any(p.startswith(line) for p in problems), problems
    assert not any(_SECRET in p or "9f8e" in p for p in problems)


def test_a_long_label_is_clipped_never_refused() -> None:
    """0.6.1 (CR-1062): a trace label is display prose: over its cap it is clipped at a
    word when read (``core.agents.clip``), never a refusal of the run."""
    assert _shape([_OK | {"label": "Amount the rate applies to " * 10}]) == []


def test_shape_problems_are_few_and_never_repeated() -> None:
    every_step_a_list = [_OK | {"step": n, "value": [n]} for n in range(1, 31)]
    problems = _shape(every_step_a_list)
    assert len(problems) == MAX_SHAPE
    assert len(set(problems)) == len(problems)
    assert _shape([_OK | {"value": [1]}]) == [
        "step 1's value must be a number, text, true/false or empty, not a list or"
        " object: trace a list as its length or its first item"
    ]  # one line, not one per member of the scalar union


_NESTED = st.recursive(
    st.just(_SECRET) | st.integers() | st.none(),
    lambda inner: st.lists(inner) | st.dictionaries(st.just(_SECRET), inner),
)


@given(_NESTED, _NESTED)
def test_no_trace_value_is_ever_quoted(value: object, uses: object) -> None:
    trace = [_OK | {"value": value, "uses": uses, "label": _SECRET}]
    assert not any(_SECRET in p for p in _shape(trace))


def test_a_claim_needs_a_param_with_something_to_try() -> None:
    scenarios = frame_dict()["scenarios"]
    scenarios[0] = scenarios[0] | {"exercises": ["rate"]}  # a request value
    problems = frame_problems(frame(scenarios=scenarios), INPUTS)
    assert problems == [
        "scenario S1 claims rate: claim only a param with options or alternatives,"
        " since code checks a claim by trying them"
    ]


def test_scenario_and_record_ids_are_unique() -> None:
    scenarios = frame_dict()["scenarios"]
    with pytest.raises(ValueError, match="IDs given more than once: S1"):
        frame(scenarios=[*scenarios, scenarios[0]])
    records = frame_dict()["records"]
    with pytest.raises(ValueError, match="IDs given more than once: DL-1"):
        frame(records=[*records, records[0]])


def test_records_without_ids_say_so_not_duplicates() -> None:
    """CR-1054: records missing ``id`` read "given more than once: None", so
    the retry chased a duplicate. Missing ids are named first."""
    records = [
        {k: v for k, v in r.items() if k != "id"} for r in frame_dict()["records"]
    ]
    with pytest.raises(ValueError, match='needs a text "id" field: record 1') as err:
        frame(records=records)
    assert "more than once" not in str(err.value)


def test_figures_in_units_names_and_reasons_are_refused() -> None:
    fields = [
        {"name": "amount_cents", "type": "int", "unit": "USD cents per 12 deals"},
        {"name": "credits_cents", "type": "int", "unit": "USD cents"},
        {
            "name": "tier",
            "type": "enum",
            "values": ["top 10", "rest"],
            "proposed": "t.tier",
        },
    ]
    proposed = {"database": {
        "tables": [{"name": "t", "why": "Holds three tiers"}],
        "columns": [{"table": "t", "name": "tier", "type": "text", "why": "The tier"}],
    }}  # fmt: skip
    framed = frame(
        record_schema={"entity": "twin deals", "fields": fields}, proposed=proposed
    )
    problems = frame_problems(framed, INPUTS)
    for expected in (
        "amount_cents's unit: 12 isn't a param",
        "tier's values: 10 isn't a param",
        "proposed ProposedTable's why: remove the number word 'three'",
    ):
        assert any(p.startswith(expected) for p in problems), (expected, problems)
