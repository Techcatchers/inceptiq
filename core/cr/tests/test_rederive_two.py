"""Act 6 at two runs (ADR 0012 §12.9), behind ``agent.TWO_RUNS``, no database, sandbox
or real model: two runs that agree replace the cells with no evaluator call; a
material difference gets one logic-only evaluator pair on today alone (no to-be
output or read sent); a clear margin picks the higher run; a margin of
``LOGIC_CLOSE_MARGIN`` or less, or no evaluation, reads the split cells ``not_run``
with ``disagree``; one passing run stands alone. k = 3 is unchanged
(``test_rederive_flow``)."""

from datetime import UTC, datetime
from typing import Any, cast

import pytest

from core.agents.protolab import agent
from core.agents.protolab.eval_schemas import EvalInput, RunSystemIn
from core.agents.protolab.inputs import Inputs, SystemIn
from core.agents.protolab.schemas import Execution, Failure, Outputs, Run
from core.agents.protolab.tests.judge import given_of, judge, reply
from core.cr import rederive, rederive_checks, rederive_spend, rederive_two
from core.cr.tests.test_rederive_flow import (
    CODE,
    NEW,
    OLD,
    _code_runs,  # pyright: ignore[reportPrivateUsage]
    _ended,  # pyright: ignore[reportPrivateUsage]
    _start,  # pyright: ignore[reportPrivateUsage]
    _wire,  # pyright: ignore[reportPrivateUsage]
)
from core.cr.tests.test_two_runs import scripted
from core.db.cr_rows import RunResult

pytestmark = pytest.mark.anyio
WRONG: Outputs = {"commission_cents": 1}
"""Run 1's misread of today on S1: a material difference."""
INPUTS = Inputs(request="Pay 8%", card="{}", systems=(SystemIn(OLD, (NEW,)),))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _runs(*, differ: bool = True, fail_two: bool = False) -> list[Run]:
    s = _start()
    expected = {o.scenario: o.outputs for o in s.behaviour.outcomes}
    one, two = rederive_checks.as_is_votes([d.run for d in _code_runs()[:2]], expected)
    if differ:
        cells = [
            c.model_copy(update={"as_is": Execution(outputs=WRONG)})
            if c.scenario == "S1"
            else c
            for c in one.cells
        ]
        one = one.model_copy(update={"cells": cells})
    if fail_two:
        failed = [Failure(kind="execution", detail="x", system=CODE.id)]
        two = two.model_copy(update={"failures": failed})
    return [one, two]


def _logic_scores(wrong: int) -> Any:
    """The run whose S1 today reads ``WRONG`` scores ``wrong`` on logic, the other 4."""

    def score(_label: str, run: RunSystemIn, section: str) -> int:
        assert section == "logic"  # act 6's pair scores logic alone
        misread = any(o.as_is == WRONG for o in run.outputs)
        return wrong if misread else 4

    return judge(score)


async def _choose(
    monkeypatch: pytest.MonkeyPatch, runs: list[Run], evaluator: Any = "unused"
) -> tuple[rederive_two.Chosen, list[tuple[str, str]]]:
    replies = {("evaluator", "evaluate"): [evaluator] * 4}
    with scripted(monkeypatch, replies) as called:
        chosen = await rederive_two.choose(
            INPUTS, _start().pinned.frame, CODE.id, runs, "t" * 32
        )
    return chosen, called


def _status(runs: list[Run], chosen: rederive_two.Chosen) -> dict[str, Any]:
    s = _start()
    found = rederive._cells(s, s.pinned.frame, {}, runs, chosen.pick)  # pyright: ignore[reportPrivateUsage]
    assert found is not None
    return {c.scenario: (c.status, c.reason) for c in found}


async def test_two_runs_that_agree_replace_the_cells_with_no_evaluator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = _runs(differ=False)
    chosen, called = await _choose(monkeypatch, runs)
    assert called == []
    assert chosen.pick is not None
    assert (chosen.pick.run, chosen.pick.verdict) == (0, "agree")
    assert _status(runs, chosen)["S1"] == ("fail", None)  # today's 6%, as k = 3


async def test_a_clear_logic_margin_picks_the_higher_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = _runs()
    chosen, called = await _choose(monkeypatch, runs, _logic_scores(wrong=2))  # 2 > 1
    assert called == [("evaluator", "evaluate")] * 2  # one pair, both orders
    assert chosen.pick is not None
    assert (chosen.pick.run, chosen.pick.verdict, chosen.pick.by) == (
        1,
        "clear",
        "evaluator",
    )
    assert chosen.evaluated is not None
    assert len(chosen.evaluated.ledger) == 2
    assert _status(runs, chosen)["S1"] == ("fail", None)  # Run 2's today ran


async def test_a_close_margin_reads_the_split_cells_not_run_disagree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = _runs()
    chosen, _ = await _choose(monkeypatch, runs, _logic_scores(wrong=3))  # margin 1
    assert chosen.pick is not None
    assert (chosen.pick.verdict, chosen.pick.by) == ("close_call", "evaluator")
    status = _status(runs, chosen)
    assert status["S1"] == ("not_run", "disagree")  # nobody is asked after signing
    assert status["S2"] == ("fail", None)  # the runs agree there: it still runs


async def test_no_evaluation_counts_as_a_close_margin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs = _runs()
    chosen, _ = await _choose(monkeypatch, runs, "not json")
    assert chosen.evaluated is not None
    assert chosen.evaluated.stored.failed == "schema_invalid"
    assert chosen.pick is not None
    assert (chosen.pick.verdict, chosen.pick.by) == ("close_call", "code")
    assert _status(runs, chosen)["S1"] == ("not_run", "disagree")


async def test_one_passing_run_stands_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    chosen, called = await _choose(monkeypatch, _runs(fail_two=True))
    assert called == []
    assert chosen.pick is not None
    assert (chosen.pick.run, chosen.pick.verdict) == (0, "single")


async def test_the_job_derives_two_runs_and_logs_the_verdict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Through the job: ``TWO_RUNS`` asks for ``TWO_LOGIC`` and logs the pick."""
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    _wire(monkeypatch, started=_start(), derived=_code_runs()[:2])
    asked: list[object] = []
    real: Any = rederive.derive_runs  # the wired fake

    async def runs_(*args: object) -> object:
        asked.append(args[-1])
        return await real(*args)

    monkeypatch.setattr(rederive, "derive_runs", runs_)
    line = await _ended()
    assert asked == [agent.TWO_LOGIC]
    assert line["outcome"] == "ok"
    assert cast("dict[str, object]", line["attrs"])["verdict"] == "agree"


async def test_act_6s_input_scores_today_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """The to-be is the signed contract's (``as_is_votes``): no to-be output, read or
    after line reaches the evaluator, and its scope says so."""
    seen: list[EvalInput] = []

    def spy(messages: Any) -> str:
        given = given_of(messages)
        seen.append(given)
        return reply(given)

    await _choose(monkeypatch, _runs(), spy)
    assert len(seen) == 2
    for given in seen:
        assert given.scope == "today"
        assert [s.sections for s in given.systems] == [["logic"]]
        for run in given.runs:
            (system,) = run.systems
            assert system.reads.to_be is None
            assert system.after == ""
            assert system.outputs
            assert all(o.to_be is None for o in system.outputs)


def test_the_spend_counts_the_evaluators_pair_too() -> None:
    derived = _code_runs()[:2]
    paid = RunResult(outcome="ok", tokens_in=100, tokens_out=10, cost_microusd=7)
    pair = [("evaluator", datetime.now(UTC), paid)] * 2
    counted = rederive_spend.attrs(derived, pair)
    assert (counted["tokens_in"], counted["tokens_out"], counted["cost_microusd"]) == (
        200,
        20,
        14,
    )
    assert counted["runs_ok"] == 2  # the evaluator isn't a run
