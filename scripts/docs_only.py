"""Is a change documentation only? Prints ``true`` or ``false`` for CI's ``changes`` job
(PRD 15 §6), which skips the long checks on ``true``.

    python3 scripts/docs_only.py HEAD^1     # HEAD against its first parent

Docs are the files no build and no test reads. Markdown under ``core/``, ``evals/``,
``plugins/`` and ``web/`` isn't docs: it's prompts, or a check reads it. Any doubt (an unknown
commit, an empty change) is ``false``, so every check runs.
"""

import re
import subprocess
import sys
from pathlib import Path

DOCS = re.compile(
    r"docs/.+\.(md|svg|png)"
    r"|(\.github/)?[^/]+\.md"
    r"|\.github/ISSUE_TEMPLATE/[^/]+"
    r"|\.claude/.+\.md"
    r"|LICENSE|NOTICE"
)


def docs_only(base: str, repo: Path) -> bool:
    # --no-renames: a file moved out of core/ into docs/ is listed at both paths.
    diff = subprocess.run(  # noqa: S603 - no shell, and CI's own argument
        ["git", "diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--"],  # noqa: S607
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    files = diff.stdout.split("\0")[:-1]
    return (
        diff.returncode == 0
        and bool(files)
        and all(DOCS.fullmatch(name) for name in files)
    )


if __name__ == "__main__":
    print("true" if docs_only(sys.argv[1], Path.cwd()) else "false")
