"""scripts/docs_only.py: only a change no check reads may skip the checks (PRD 15 §6)."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "docs_only.py"
spec = importlib.util.spec_from_file_location("docs_only", SCRIPT)
assert spec
assert spec.loader
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def git(repo: Path, *args: str) -> None:
    who = ["-c", "user.name=T", "-c", "user.email=t@example.com"]
    subprocess.run(  # noqa: S603 - our own arguments
        ["git", *who, *args],  # noqa: S607
        cwd=repo,
        check=True,
        capture_output=True,
    )


def commit(repo: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "test: files")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    commit(tmp_path, {"core/a.md": "one\ntwo\nthree\n", "docs/b.md": "b\n"})
    return tmp_path


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        (["README.md", "docs/prd/README.md", "docs/images/flow.svg"], True),
        ([".github/pull_request_template.md", ".github/ISSUE_TEMPLATE/bug.yml"], True),
        ([".claude/rules/backend.md", "LICENSE", "docs/a file, spaced.md"], True),
        (["README.md", "core/facts.py"], False),
        (["docs/prd/tools/diagrams.py"], False),  # ruff reads it
        (["core/agents/logiq/prompts/matcher.md"], False),  # a prompt
        (["web/AGENTS.md"], False),  # Prettier reads it
        ([".github/workflows/ci.yml"], False),
        ([".claude/settings.json"], False),
        ([".env.example"], False),
        (["Makefile"], False),
    ],
)
def test_only_files_no_check_reads_are_docs(
    repo: Path, changed: list[str], expected: bool
) -> None:
    commit(repo, dict.fromkeys(changed, "new\n"))
    assert script.docs_only("HEAD^1", repo) is expected


def test_code_moved_or_deleted_is_not_docs(repo: Path) -> None:
    git(repo, "mv", "core/a.md", "docs/a.md")
    git(repo, "commit", "-m", "test: move")
    assert script.docs_only("HEAD^1", repo) is False
    git(repo, "rm", "docs/a.md")
    git(repo, "commit", "-m", "test: delete")
    assert script.docs_only("HEAD^1", repo) is True
    assert script.docs_only("HEAD~2", repo) is False


@pytest.mark.parametrize("base", ["", "HEAD", "0" * 40])
def test_any_doubt_runs_every_check(repo: Path, base: str) -> None:
    """A scheduled run has no base, a new branch's is all zeros."""
    assert script.docs_only(base, repo) is False
