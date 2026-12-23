"""The smoke eval (PRD 15 §7): `make eval AGENT=_smoke`. Live: the simulator calls `fast`."""

from pathlib import Path

import pytest

from evals._smoke.smoke import root_agent
from evals.harness import EvalRun, evaluate

SMOKE = Path(__file__).parent / "_smoke" / "smoke.evalset.json"


@pytest.mark.eval
@pytest.mark.anyio
async def test_smoke(eval_run: EvalRun) -> None:
    failures = await evaluate(eval_run, SMOKE, root_agent)
    assert failures is None, failures
