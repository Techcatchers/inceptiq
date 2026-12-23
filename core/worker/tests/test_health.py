"""The worker's health check runs every few seconds, so it must stay cheap to start."""

import subprocess
import sys


def test_the_check_does_not_import_the_app() -> None:
    probe = (
        "import sys, core.worker.health;"
        "heavy = ('core.agents', 'core.cr', 'core.db', 'core.llm', 'core.worker.main');"
        "print([m for m in sys.modules if m.startswith(heavy)])"
    )
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed program
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "[]"
