"""PROTOLAB's Evaluation eval (ADR 0012 §12.10), paid and local only:
``IQ_EVAL_EVALUATOR=<alias> GCP_PROJECT=<your-gcp-project> make eval
AGENT=evaluator``. It calls one evaluator alias, two orders per case, and no generator.
Unset, it skips, so a plain ``make eval`` never pays for it; any value but the three
candidates stops the run (``evaluate.evaluator_alias``). The evaluator chosen is the
cheapest candidate that meets every gate."""

import os

import pytest

from evals.harness import EvalRun
from evals.protolab import evaluate, evaluate_metrics

pytestmark = [
    pytest.mark.eval,
    pytest.mark.anyio,
    pytest.mark.skipif(
        not os.environ.get("IQ_EVAL_EVALUATOR"),
        reason="pick the evaluator to measure: IQ_EVAL_EVALUATOR=<alias>",
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_evaluator_choice(eval_run: EvalRun) -> None:
    alias = evaluate.evaluator_alias(os.environ["IQ_EVAL_EVALUATOR"])
    done = await evaluate.run_set(eval_run, alias)
    assert not evaluate_metrics.failed(done.summary), done.summary
