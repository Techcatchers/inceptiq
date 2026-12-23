"""ADR 0012 §12.10's recorded metrics for two runs, on a scripted simulation (no model,
no sandbox): Run 2's cases added and split, refused cases, the picks' verdicts. A k = 3
outcome scores none of them, and ``repeat_consistency`` waits for three runs."""

from typing import Any, cast

import pytest

from core.agents.protolab.tests.world import GROSS_TO_BE, INPUTS
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from core.cr.tests.test_two_runs import scripted, two_replies
from evals.protolab import cases, metrics, run
from evals.protolab.case_metrics import case_scores
from evals.protolab.cases import Case, Expect

pytestmark = pytest.mark.anyio
CASE = Case("world", Read(INPUTS, []), Expect())


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _two(monkeypatch: pytest.MonkeyPatch, **script: Any) -> Outcome:
    with scripted(monkeypatch, two_replies(**script)):
        return await simulate_inputs(
            Read(INPUTS, []), cast("Any", FakeSandbox()), "t", two=True
        )


async def test_run_2s_cases_are_counted_and_a_split_case_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _two(monkeypatch, run2=GROSS_TO_BE)
    scores = metrics.score(CASE, done)
    assert scores["simulated"] == 1.0
    assert (scores["cases_added"], scores["cases_split"]) == (1.0, 1.0)  # R2-01 nets
    assert (scores["cases_refused"], scores["frame_swapped"]) == (0.0, 0.0)
    assert (scores["close_calls"], scores["single_systems"]) == (1.0, 0.0)
    # S1 and S3 agree; S3 stays since 0.6.1 (its claim dropped, its change shown)
    assert scores["generator_agreement"] == pytest.approx(2 / 4)
    assert scores["repeat_consistency"] is None  # across three eval runs (step 7)


async def test_refused_cases_score_as_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = {"records": [{"id": "x", "amount_cents": 1}], "scenarios": []}
    done = await _two(monkeypatch, cases=[bad, bad])
    scores = case_scores(done)
    assert (scores["cases_refused"], scores["cases_added"]) == (1.0, 0.0)
    assert scores["generator_agreement"] == 1.0


def test_k3_scores_no_case_metric() -> None:
    assert case_scores(Outcome("ok")) == {}


@pytest.mark.parametrize(("value", "two"), [("", True), ("0", False), ("1", True)])
def test_the_two_run_flag_reads_only_its_three_values(value: str, two: bool) -> None:
    assert run.two_runs_flag(value) is two  # unset follows agent.TWO_RUNS, on at 0.6.0


@pytest.mark.parametrize("value", ["true", "yes", "2", " 1"])
def test_any_other_two_run_flag_fails_loudly(value: str) -> None:
    with pytest.raises(ValueError, match="IQ_EVAL_TWO_RUNS"):
        run.two_runs_flag(value)


def test_only_cases_re_runs_the_named_cases_and_refuses_a_typo() -> None:
    _, dev = cases.load(cases.DEV, None)
    assert run.only_cases(dev, "") == dev
    picked = run.only_cases(dev, "pricing-rule,commission-cr1042")
    assert [c.id for c in picked] == ["commission-cr1042", "pricing-rule"]
    with pytest.raises(ValueError, match="IQ_EVAL_CASES"):
        run.only_cases(dev, "pricing-rule,no-such-case")
