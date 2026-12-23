"""The harness end to end through ADK's real eval loop, offline. The model is faked at the
``core.llm`` facade (LiteLLM's ``mock_response``), so there are no credentials and no network.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from core import llm
from core.agents.runtime.evaluation import metric
from evals import harness
from evals._smoke.smoke import root_agent
from evals.upload_results import ResultRow

SMOKE_DIR = Path(harness.__file__).parent / "_smoke"
STOP = "</finished>"  # ADK's user-simulator stop signal
FIELDS_08_3 = [
    "run_id", "eval", "case_id", "metric", "value", "baseline_value", "model",
    "prompt_hash", "dataset_version", "git_sha", "tokens", "cost_usd",
]  # fmt: skip

never = metric(lambda _reply: 0.0)  # a metric every case fails


@pytest.fixture
def model_calls(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    for name, value in llm.stand_in_env().items():  # what config/models.yaml references
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    calls: list[str] = []
    real = llm.acompletion

    async def fake(alias: str, **kwargs: Any) -> Any:
        calls.append(alias)
        return await real(alias, mock_response=STOP, **kwargs)

    monkeypatch.setattr(llm, "acompletion", fake)
    yield calls
    llm.router.cache_clear()


def _run(tmp_path: Path) -> harness.EvalRun:
    return harness.EvalRun(
        run_id="ev_test", git_sha="0123abc", out_dir=tmp_path / "out"
    )


def _eval_dir(tmp_path: Path, config: dict[str, object]) -> Path:
    eval_set = tmp_path / "smoke.evalset.json"
    eval_set.write_bytes((SMOKE_DIR / "smoke.evalset.json").read_bytes())
    (tmp_path / "test_config.json").write_text(json.dumps(config), encoding="utf-8")
    return eval_set


@pytest.mark.anyio
async def test_smoke_writes_rows(model_calls: list[str], tmp_path: Path) -> None:
    run = _run(tmp_path)
    assert (
        await harness.evaluate(run, SMOKE_DIR / "smoke.evalset.json", root_agent)
        is None
    )
    assert model_calls == ["fast"]  # the simulator's one turn, by alias
    lines = run.path.read_text(encoding="utf-8").splitlines()
    assert list(json.loads(lines[0])) == FIELDS_08_3
    rows = {r.metric: r for r in map(ResultRow.model_validate_json, lines)}
    smoke = rows["smoke_replied"]
    assert (smoke.run_id, smoke.eval, smoke.case_id, smoke.value) == (
        "ev_test",
        "_smoke",
        "smoke-1",
        1.0,
    )
    assert smoke.git_sha == "0123abc"
    assert len(smoke.dataset_version) == 12
    assert rows["token_usage_v1"].value is None  # the fixed-reply agent calls no model,
    assert smoke.tokens is None  # so ADK reports no token count rather than a made-up 0


@pytest.mark.anyio
async def test_failing_case_still_writes_rows(
    model_calls: list[str], tmp_path: Path
) -> None:
    config = {
        "criteria": {"never": 1.0},
        "custom_metrics": {"never": {"code_config": {"name": f"{__name__}.never"}}},
    }
    run = _run(tmp_path)
    failures = await harness.evaluate(run, _eval_dir(tmp_path, config), root_agent)
    assert failures is not None
    assert "never" in failures
    rows = map(
        ResultRow.model_validate_json, run.path.read_text(encoding="utf-8").splitlines()
    )
    assert [r.value for r in rows if r.metric == "never"] == [0.0]
    assert model_calls == ["fast"]


@pytest.mark.anyio
async def test_simulator_model_other_than_fast_is_rejected(
    model_calls: list[str], tmp_path: Path
) -> None:
    config = {"criteria": {}, "user_simulator_config": {"model": "some-other-model"}}
    with pytest.raises(ValueError, match="'fast' alias"):
        await harness.evaluate(_run(tmp_path), _eval_dir(tmp_path, config), root_agent)
    assert model_calls == []
