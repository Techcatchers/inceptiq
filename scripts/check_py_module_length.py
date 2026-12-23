"""Fail when a Python module exceeds MAX code lines (blank and comment-only lines excluded).

PRD 13 §2. Called by pre-commit with the staged files, or with no args to scan the repo.
"""

import sys
from pathlib import Path

MAX = 400
ROOTS = ("core", "plugins", "evals", "synthetic", "scripts", "sandbox")


def code_lines(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    return sum(
        1 for line in lines if line.strip() and not line.lstrip().startswith("#")
    )


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv] or [p for r in ROOTS for p in Path(r).rglob("*.py")]
    over = [
        (p, n)
        for p in files
        if p.suffix == ".py"
        and "migrations" not in p.parts
        and (n := code_lines(p)) > MAX
    ]
    for p, n in over:
        sys.stderr.write(f"{p}: {n} code lines > {MAX}; split it (PRD 13 §2)\n")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
