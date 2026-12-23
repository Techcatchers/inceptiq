"""Eval session wiring (PRD 08 §3): `make eval AGENT=… SUBSET=…` is one EvalRun per session."""

import pytest

from core import tracing
from evals.harness import EvalRun, start_run


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--subset", type=int, help="run only the first N cases of each eval set"
    )


@pytest.fixture(scope="session", autouse=True)
def _traces() -> None:
    """Each model call goes to ``OTEL_EXPORTER_OTLP_ENDPOINT`` when it's set."""
    tracing.configure()


@pytest.fixture(scope="session")
def eval_run(request: pytest.FixtureRequest) -> EvalRun:
    return start_run(subset=request.config.getoption("subset"))
