"""PROTOLAB's evals (ADR 0012 §10): `make eval AGENT=protolab SUBSET=1`, run locally
only. Live: they call the `workhorse` and `crosscheck` aliases and run the code in a
real sandbox (IQ_SANDBOX_URL, or a container built from sandbox/ like the attack
tests'), so they cost money and run only when asked. The held-out set runs only with
IQ_EVAL_HELD_OUT=1, once per prompt version."""

import os

import pytest

from core.tests.sandbox_box import box, compose
from evals.harness import EvalRun
from evals.protolab import cases, live_metrics, metrics
from evals.protolab.run import Scored, run_set

__all__ = ["box", "compose"]  # the sandbox container, when IQ_SANDBOX_URL is unset

pytestmark = [pytest.mark.eval, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def sandbox_url(request: pytest.FixtureRequest) -> str:
    """The sandbox to run in: IQ_SANDBOX_URL when set, else a fresh container."""
    if url := os.environ.get("IQ_SANDBOX_URL"):
        return url
    return request.getfixturevalue("box")[1]  # Docker only when needed


def assert_gates(scored: Scored) -> None:
    for case, scores in scored.cases.items():
        assert scores["simulated"] == 1.0, (case, scored.outcomes[case])
        for metric, gate in metrics.GATES.items():
            value = scores.get(metric)
            assert value is None or value >= gate, (case, metric, value)
        for metric in metrics.ZERO:
            assert not scores.get(metric), (case, metric)
    for metric, gate in metrics.SET_GATES.items():
        values = [v for s in scored.cases.values() if (v := s.get(metric)) is not None]
        if values:
            mean = sum(values) / len(values)
            assert mean >= gate, (metric, round(mean, 3))


async def test_protolab_simulate(eval_run: EvalRun, sandbox_url: str) -> None:
    """ADR 0012 §10's dev set, first cut (6 cases)."""
    assert_gates(await run_set(eval_run, cases.DEV, sandbox_url))


HELD_OUT = pytest.mark.skipif(
    os.environ.get("IQ_EVAL_HELD_OUT") != "1",
    reason="the held-out set runs once per prompt version: IQ_EVAL_HELD_OUT=1",
)


@HELD_OUT
async def test_protolab_simulate_held_out(eval_run: EvalRun, sandbox_url: str) -> None:
    assert_gates(await run_set(eval_run, cases.HELD_OUT, sandbox_url))


async def test_protolab_code_only(eval_run: EvalRun, sandbox_url: str) -> None:
    """CR-1061's shape: code with no database or data model proposes no table."""
    assert_gates(await run_set(eval_run, cases.CODE_ONLY, sandbox_url))


async def test_protolab_rounding(eval_run: EvalRun, sandbox_url: str) -> None:
    """CR-1063's shape (0.7.0): a decimal output declared first, with the request's
    rounding rule, and every stored figure of it rounded by code."""
    assert_gates(await run_set(eval_run, cases.ROUNDING, sandbox_url))


async def test_protolab_inherited(eval_run: EvalRun, sandbox_url: str) -> None:
    """ADR 0015 §4's dev cases: a signed contract's scenarios run again on the new
    frame (``make eval AGENT=protolab_inherited``)."""
    assert_gates(await run_set(eval_run, cases.INHERITED, sandbox_url))


@HELD_OUT
async def test_protolab_inherited_held_out(eval_run: EvalRun, sandbox_url: str) -> None:
    """The planted regression: it must read changed and unexplained."""
    assert_gates(await run_set(eval_run, cases.HELD_OUT_INHERITED, sandbox_url))


@pytest.mark.skipif(  # evaluated before any fixture, so no sandbox starts for it
    "config.getoption('subset')",
    reason="the live set runs whole: make eval AGENT=protolab_live, no SUBSET",
)
async def test_protolab_live(eval_run: EvalRun, sandbox_url: str) -> None:
    """0.6.2's live-shaped set (CR-1060, CR-1061 and CR-1062's shapes): every gate, and
    per case each run's own as-is, its decided params used in the to-be and every text
    output's values at 1 (``live_metrics.GATED``). Paid, and whole only, never in a
    ``SUBSET`` run."""
    scored = await run_set(eval_run, cases.LIVE, sandbox_url)
    for case, scores in scored.cases.items():
        assert not live_metrics.failed(scores), (case, live_metrics.failed(scores))
    assert_gates(scored)
