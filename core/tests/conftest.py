"""A small synthetic repo for the code-index tests (ADR 0005), committed with git."""

import ast
import os
import subprocess
from pathlib import Path

import pytest

from core.indexer import IndexedNode, is_test

FILES = {
    "app/commission/rates.py": '''"""Commission rates."""


def commission_rate(deal):
    """The rate for one closed deal."""
    return 8 if deal.closed else 0


def net_of_credits(amount, credits):
    remaining = amount
    for credit in credits:
        remaining -= credit.customer_credit_amount
    return remaining
''',
    "app/commission/payout.py": """from app.commission.rates import commission_rate, net_of_credits


class Payout:
    def compute(self, deal):
        return net_of_credits(deal.amount, deal.credits) * commission_rate(deal)
""",
    "app/util.py": """def format_money(cents):
    return f"{cents / 100:.2f}"
""",
    # named like the query: it must never rank
    "tests/test_net_of_credits.py": """from app.commission.rates import net_of_credits


def test_net_of_credits_customer_credits_commission():
    assert net_of_credits(10, []) == 10
""",
    "app/doctype/sales_commission/sales_commission.json": '{"fields": [{"fieldname": "clawback_window"}]}\n',
    "app/doctype/sales_commission/test_records.json": '[{"clawback_window": 3}]\n',
    "app/schemas/fixtures/demo.json": '{"clawback_window": 3}\n',
    "app/schemas/big.json": '{"clawback_window": "' + "x" * (300 << 10) + '"}\n',
}


def git(cwd: Path, *args: str) -> str:
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Dev",
        "GIT_AUTHOR_EMAIL": "dev@example.com",
        "GIT_COMMITTER_NAME": "Dev",
        "GIT_COMMITTER_EMAIL": "dev@example.com",
    }
    argv = ["git", *args]
    res = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, check=True)  # noqa: S603 - a test fixture
    return res.stdout.decode().strip()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def remote(tmp_path: Path) -> tuple[Path, str]:
    """The synthetic repo and its HEAD."""
    repo = tmp_path / "remote"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    return repo, commit(repo, FILES, "feat: commission rates")


def ast_nodes(tree: Path) -> list[IndexedNode]:
    """What the indexer would give for the repo's Python files, without CodeGraph."""
    out: list[IndexedNode] = []
    for f in sorted(tree.rglob("*.py")):
        path = f.relative_to(tree).as_posix()
        lines = f.read_text().count("\n")
        out.append(
            IndexedNode(
                path,
                "file",
                f.name,
                None,
                path,
                1,
                lines,
                None,
                None,
                "python",
                is_test(path),
            )
        )
        for top in ast.parse(f.read_text()).body:
            inner = (
                [
                    (top.name, n, "method")
                    for n in top.body
                    if isinstance(n, ast.FunctionDef)
                ]
                if isinstance(top, ast.ClassDef)
                else []
            )
            if isinstance(top, ast.FunctionDef):
                inner = [("", top, "function")]
            for cls, fn, kind in inner:
                qual = f"{cls}::{fn.name}" if cls else fn.name
                end = fn.end_lineno or fn.lineno
                out.append(
                    IndexedNode(
                        f"{path}#{qual}",
                        "symbol",
                        fn.name,
                        kind,
                        path,
                        fn.lineno,
                        end,
                        None,
                        None,
                        "python",
                        is_test(path),
                    )
                )
    return out
