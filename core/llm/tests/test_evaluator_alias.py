"""Every alias file in ``config/``: the same aliases in each, and the evaluator never the
same model as either generator (ADR 0012 §12.3)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from core import llm

FILES = sorted(llm.CONFIG_DIR.glob("models*.yaml"))


def _models(path: Path) -> dict[str, dict[str, Any]]:
    config: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {m["model_name"]: m["litellm_params"] for m in config["model_list"]}


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_file_serves_the_default_ones_aliases(path: Path) -> None:
    assert list(_models(path)) == list(_models(llm.models_file("")))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_the_evaluator_runs_on_neither_generators_model(path: Path) -> None:
    model = {alias: params["model"] for alias, params in _models(path).items()}
    assert model["workhorse"] != model["crosscheck"]
    assert model["evaluator"] not in {model["workhorse"], model["crosscheck"]}


def test_iq_models_picks_a_file_and_a_typo_stops_the_app() -> None:
    assert llm.models_file("").name == "models.yaml"
    assert llm.models_file("gemini").name == "models.gemini.yaml"
    assert llm.models_file("vertex").name == "models.vertex.yaml"
    for typo in ("vertx", "../models", "gemini.yaml"):
        with pytest.raises(llm.ModelConfigError, match="there are"):
            llm.models_file(typo)
