"""Loaded before any test module, under every test path.

Importing LiteLLM calls python-dotenv's ``load_dotenv()``, which would pull a developer's
real ``.env`` into the test process and change what ``Settings`` sees. Tests set their own
environment, so ``.env`` is never read while they run.
"""

import os

os.environ["PYTHON_DOTENV_DISABLED"] = "1"

import pytest


@pytest.fixture
def k3(monkeypatch: pytest.MonkeyPatch) -> None:
    """PROTOLAB's k = 3 runs, for a test of that path: two runs are the default since
    0.6.0 (ADR 0012 §12.14 row 7), and k = 3 stays for old rows and ``IQ_EVAL_TWO_RUNS=0``."""
    from core.agents.protolab import agent  # noqa: PLC0415 - only for the tests that ask

    monkeypatch.setattr(agent, "TWO_RUNS", False)


@pytest.fixture
def asks_at_understand(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOGIQ asking the Clarifier's questions at once, as before 0.12.0, for a test of
    who is asked (routing, assigning, the loop) rather than when: since 0.12.0 they wait
    for the explore job's Explorer (``understand.HOLD``)."""
    from core.cr import understand  # noqa: PLC0415 - only for the tests that ask

    monkeypatch.setattr(understand, "HOLD", False)
