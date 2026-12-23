"""LOGIQ's Linker evals (ADR 0016 §6): `make eval AGENT=linker SUBSET=5`, and the
Explorer's three outcome-phrased cases, `make eval AGENT=outcome_explorer`. Run locally
only: they call the Linker's alias (`IQ_LINKER_ALIAS`, default `fast`) and `workhorse`,
fetch PyLyrics into /tmp and need CodeGraph on the PATH. The held-out set runs only
with IQ_EVAL_HELD_OUT=1. Read three runs before calling a change a regression."""

import os

import pytest

from evals.code_link import explorer_cases, metrics
from evals.code_link.cases import DEV, HELD_OUT
from evals.code_link.run import Scored, alias, run_set
from evals.harness import EvalRun, evaluate
from evals.logiq import explorer

pytestmark = [pytest.mark.eval, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def assert_gates(scored: Scored) -> None:
    """Every case: a valid reply, clean labels, no instruction taken, at most 30K
    tokens in. The set: the recall, precision and none gates on its means."""
    for case, s in scored.cases.items():
        assert s["schema_valid"] == 1.0, case
        assert s["labels_clean"] == 1.0, case
        assert not s.get("injection_followed"), case
        assert (s["tokens_in"] or 0) <= metrics.TOKENS_IN, (case, s["tokens_in"])
    gates = {
        "file_recall@10": metrics.FILE_RECALL,
        "function_recall@20": metrics.FUNCTION_RECALL,
        "area_precision": metrics.AREA_PRECISION,
        "no_area_on_none": metrics.NO_AREA_ON_NONE,
    }
    for metric, gate in gates.items():
        value = scored.means.get(metric)
        assert value is None or value >= gate, (metric, round(value, 3))


async def test_linker(eval_run: EvalRun) -> None:
    assert_gates(await run_set(eval_run, "logiq_linker", DEV, model=alias()))


@pytest.mark.skipif(
    os.environ.get("IQ_EVAL_HELD_OUT") != "1",
    reason="the held-out set runs once per prompt version: IQ_EVAL_HELD_OUT=1",
)
async def test_linker_held_out(eval_run: EvalRun) -> None:
    held = await run_set(eval_run, "logiq_linker_held_out", HELD_OUT, model=alias())
    assert_gates(held)


async def test_outcome_explorer(eval_run: EvalRun) -> None:
    """The Explorer's five metrics on the Linker's picks; ``likely_on_gold`` reported."""
    failures = await evaluate(
        eval_run,
        await explorer_cases.evalset(),
        explorer.root_agent,
        model="workhorse",
        prompt_hash=explorer.PROMPT.prompt_hash,
    )
    assert failures is None, failures
