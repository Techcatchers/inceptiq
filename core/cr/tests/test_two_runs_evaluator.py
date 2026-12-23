"""ADR 0012 §12.6 and §12.7's evaluator inside the two-run pipeline (behind ``TWO_RUNS``),
no database: both orders, reconciled by run and never by label; an order flip as a
tie; one order alone; neither, so code picks. The evaluator is scripted by what each
run does (its ``after`` line), whatever label it carries in that order."""

from typing import Any

import pytest

from core.agents.protolab.eval_schemas import RunSystemIn
from core.agents.protolab.tests.judge import given_of, judge, reply
from core.agents.protolab.tests.world import GROSS_TO_BE, TO_BE, logic
from core.cr.tests.test_two_runs import _simulate, scripted, two_replies  # pyright: ignore[reportPrivateUsage]
from core.logging import captured

pytestmark = pytest.mark.anyio
GROSS_AFTER = "Pays the new rate on the gross amount"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _replies(evaluator: Any, run1: str = GROSS_TO_BE) -> Any:
    """Run 1 reads gross (its own after line), Run 2 nets: the cells differ."""
    replies = two_replies(run1=run1, run2=TO_BE, evaluator=evaluator)
    if run1 == GROSS_TO_BE:
        gross = logic(GROSS_TO_BE, after=[{"text": GROSS_AFTER}]).model_dump_json()
        replies["workhorse", "logic"] = [gross] * 2
    return replies


def _net_wins(_label: str, run: RunSystemIn, section: str) -> int:
    """Scores by what the run does: the netting program is right on substance."""
    if GROSS_AFTER in run.after and section in {"logic", "edge_cases"}:
        return 1
    return 4


async def test_a_clear_margin_picks_run_2_in_both_orders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run 2 is ``b`` in order 1 and ``a`` in order 2: mapped back to runs, both
    orders agree, so substance 12 against 9 is clear (margin above 2)."""
    with scripted(monkeypatch, _replies(judge(_net_wins))) as called:
        done = await _simulate()
    assert called.count(("evaluator", "evaluate")) == 2
    (p,) = done.pick_rows
    assert (p.run, p.verdict, p.by) == (1, "clear", "evaluator")
    assert p.substance == [6.0, 12.0]
    marks = {c.scenario: (c.agreement, c.picked) for c in done.matrix.cells}
    assert marks["S2"] == ("differ", 1)  # Run 2's figure, Run 1's beside it
    assert done.evaluation is not None
    one, two = done.evaluation.orders
    assert one is not None
    assert two is not None
    assert one.systems[0].sections[0].a.score == 1  # logic: Run 1 is a
    assert two.systems[0].sections[0].a.score == 4  # Run 2 is a
    assert [m for m, _, _ in done.ledger][-2:] == ["evaluator", "evaluator"]


async def test_an_order_flip_counts_as_a_tie_and_is_logged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Position bias: ``a`` always wins logic by more than the margin. Each order
    names another run, so logic is a tie, the margin is none: a close call."""

    def first_wins(label: str, _run: RunSystemIn, section: str) -> int:
        return (4 if label == "a" else 0) if section == "logic" else 4

    with captured() as logs, scripted(monkeypatch, _replies(judge(first_wins))):
        done = await _simulate()
    (p,) = done.pick_rows
    assert (p.verdict, p.by) == ("close_call", "evaluator")
    assert p.substance == [10.0, 10.0]  # logic at its mean, 2, for both runs
    flips = [e for e in logs if e["event"] == "evaluation.order_flip"]
    assert [e["attrs"] for e in flips] == [{"section": "logic"}]


async def test_one_order_alone_stands_and_its_flips_are_not_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The order showing Run 2 as ``a`` never validates (twice): order 1's scores
    stand alone, mapped to runs as they were labelled there."""

    def only_run_1_as_a(messages: Any) -> str:
        given = given_of(messages)
        a = next(r for r in given.runs if r.label == "a")
        if GROSS_AFTER not in a.systems[0].after:
            return "not json"
        return reply(given, _net_wins)

    with scripted(monkeypatch, _replies(only_run_1_as_a)):
        done = await _simulate()
    assert done.evaluation is not None
    assert done.evaluation.orders[0] is not None
    assert (done.evaluation.orders[1], done.evaluation.failed) == (None, None)
    (p,) = done.pick_rows
    assert (p.run, p.verdict) == (1, "clear")


async def test_no_evaluation_leaves_an_agreeing_system_to_codes_choice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both orders fail and no figure differs: ``agree``, by code, Run 1."""
    with scripted(monkeypatch, _replies("not json", run1=TO_BE)):
        done = await _simulate()
    assert done.evaluation is not None
    assert done.evaluation.failed == "schema_invalid"
    (p,) = done.pick_rows
    assert (p.run, p.verdict, p.by) == (0, "agree", "code")
    assert {c.agreement for c in done.matrix.cells} == {"agree"}


async def test_a_provider_failure_on_both_orders_is_recorded_as_such(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def down(_messages: Any) -> str:
        raise ConnectionError

    with scripted(monkeypatch, _replies(down)):
        done = await _simulate()
    assert done.evaluation is not None
    assert done.evaluation.failed == "provider_error"
    (p,) = done.pick_rows
    assert (p.verdict, p.by) == ("close_call", "code")  # the figures differ
