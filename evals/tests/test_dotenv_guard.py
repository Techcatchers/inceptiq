"""Verify the root conftest.py's PYTHON_DOTENV_DISABLED guard reaches evals tests.

If a developer runs ``uv run pytest evals`` directly (not from the root), the root
conftest.py may not be on pytest's path and the guard would not apply.  This test fails
in that case, surfacing the problem immediately.

No DB, no network: pure environment check.
"""

import os


def test_python_dotenv_disabled_is_set_for_evals_tests() -> None:
    """The root conftest.py sets PYTHON_DOTENV_DISABLED = '1' at import time.
    pytest loads every parent conftest.py when invoked from the root (``make test-int``,
    ``make check``), so this variable must be present for all test paths including evals/.

    If this fails when running ``pytest evals/`` directly, run from the project root
    instead: ``uv run pytest evals/`` from the repo root (where ``pyproject.toml`` is).
    """
    assert os.environ.get("PYTHON_DOTENV_DISABLED") == "1", (
        "PYTHON_DOTENV_DISABLED is not set.  "
        "Run pytest from the project root so the root conftest.py is loaded, "
        "or add ``import os; os.environ['PYTHON_DOTENV_DISABLED'] = '1'`` "
        "to evals/conftest.py."
    )
