"""The risk facts of ADR 0005 §6, on a scripted synthetic history (``conftest.py``)."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from core import facts, workspace
from core.indexer import Index, IndexedEdge, IndexedNode
from core.tests.conftest import ast_nodes, git

ORG = "org-1"
RATES, PAYOUT, UTIL = (
    "app/commission/rates.py",
    "app/commission/payout.py",
    "app/util.py",
)
TEST = "tests/test_net_of_credits.py"
EMAILS = ("dev@example.com", "Ann@Example.com", "ann@example.com", "bob@example.com")
CODEOWNERS = """\
# synthetic owners
*                 @kestrel-co/everyone
/app/             @lead-b @lead-a
/app/*.py         @lead-c @lead-a   # a wildcard last segment stops at app/
commission        @kestrel-co/payments @ada owner@example.com
/tests/           owner@example.com
"""


def change(repo: Path, path: str, message: str, author: str) -> None:
    with (repo / path).open("a") as f:
        f.write(f"# {message}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", f"--author={author}", "-m", message)


def scripted(repo: Path) -> None:
    """On top of ``remote``'s first commit (Dev, every file): two fixes by Ann (one
    address, two spellings), a chore by Bob, and a side branch merged with a merge
    commit, which the log leaves out."""
    change(repo, RATES, "fix: net of credits", "Ann Lee <Ann@Example.com>")
    (repo / PAYOUT).write_text((repo / PAYOUT).read_text() + "# rounding\n")
    change(repo, RATES, "fix(rates): rounding", "Ann Lee <ann@example.com>")
    change(repo, UTIL, "chore: tidy", "Bob <bob@example.com>")
    git(repo, "checkout", "-q", "-b", "side")
    change(repo, UTIL, "feat: side", "Cy <cy@example.com>")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge branch side", "side")


def index_of(tree: Path, *, with_tests: bool = True) -> Index:
    nodes = [n for n in ast_nodes(tree) if with_tests or not n.is_test]
    nodes.append(
        IndexedNode(
            f"{PAYOUT}#Payout", "symbol", "Payout", "class", PAYOUT, 4, 6,
            None, None, "python", False,
        )
    )  # fmt: skip
    edges = [
        IndexedEdge(PAYOUT, RATES, "imports", False),
        IndexedEdge(f"{PAYOUT}#Payout::compute", f"{RATES}#commission_rate", "calls", False),
        IndexedEdge(f"{PAYOUT}#Payout::compute", f"{RATES}#net_of_credits", "calls", False),
        IndexedEdge(f"{PAYOUT}#Payout", f"{PAYOUT}#Payout::compute", "contains", False),
    ]  # fmt: skip
    if with_tests:
        edges += [
            IndexedEdge(TEST, RATES, "imports", False),
            IndexedEdge(
                f"{TEST}#test_net_of_credits_customer_credits_commission",
                f"{RATES}#net_of_credits",
                "calls",
                False,
            ),
        ]
    return Index(nodes=nodes, edges=edges)


def test_history_is_the_non_merge_commits_with_their_paths(
    remote: tuple[Path, str],
) -> None:
    repo, _ = remote
    scripted(repo)
    log = workspace.history(repo)
    by_subject = {c.subject: c for c in log}  # one second apart at most: no order
    assert len(log) == 5
    assert set(by_subject) == {
        "feat: side",
        "chore: tidy",
        "fix(rates): rounding",
        "fix: net of credits",
        "feat: commission rates",
    }
    rounding = by_subject["fix(rates): rounding"]
    assert rounding.paths == (PAYOUT, RATES)
    assert (rounding.author_name, rounding.author_email) == (
        "Ann Lee",
        "ann@example.com",
    )
    assert TEST in by_subject["feat: commission rates"].paths


def test_counts_owners_and_tests_match_the_scripted_history(
    remote: tuple[Path, str],
) -> None:
    repo, _ = remote
    scripted(repo)
    out = facts.file_attrs(
        index_of(repo), workspace.history(repo), CODEOWNERS, org_id=ORG
    )
    ann, dev = (
        facts.identity_key(ORG, e) for e in ("ann@example.com ", "DEV@example.com")
    )
    assert out[RATES] == {
        "churn_365d": 3,
        "fix_commits_365d": 2,
        "top_authors": [
            {"identity_key": ann, "display_name": "Ann Lee", "commits": 2},
            {"identity_key": dev, "display_name": "Dev", "commits": 1},
        ],
        "owner_teams": ["kestrel-co/payments"],  # the last match, its team over logins
        "test_files": [TEST],
    }
    assert (out[PAYOUT].get("churn_365d"), out[PAYOUT].get("fix_commits_365d")) == (
        2,
        1,
    )
    assert out[PAYOUT].get("test_files") == []  # no test reaches it: a coverage gap
    assert (out[UTIL].get("churn_365d"), out[UTIL].get("fix_commits_365d")) == (3, 0)
    assert len(out[UTIL].get("top_authors", [])) == 3
    assert out[UTIL].get("owner_teams") == [
        "lead-a",
        "lead-c",
    ]  # no team: sorted logins
    assert "owner_teams" not in out[TEST]  # its last match names only an email
    calls = facts.symbol_attrs(index_of(repo))
    assert calls[f"{RATES}#net_of_credits"] == {
        "call_sites": 1
    }  # the test's call not counted
    assert calls[f"{RATES}#commission_rate"] == {"call_sites": 1}
    assert calls[f"{PAYOUT}#Payout::compute"] == {"call_sites": 0}
    assert f"{PAYOUT}#Payout" not in calls  # a class: no key


def test_no_raw_email_in_the_output(remote: tuple[Path, str]) -> None:
    repo, _ = remote
    scripted(repo)
    change(
        repo, UTIL, "fix: named like an address", "eve@example.com <eve@example.com>"
    )
    out = json.dumps(
        facts.file_attrs(
            index_of(repo), workspace.history(repo), CODEOWNERS, org_id=ORG
        )
    ).lower()
    assert "@" not in out
    for email in (*EMAILS, "cy@example.com", "eve@example.com", "owner@example.com"):
        assert email.lower() not in out


def test_under_half_conventional_leaves_fix_counts_absent(
    remote: tuple[Path, str],
) -> None:
    repo, _ = remote  # 1 of 4 conventional (2 of 4 would count)
    change(repo, RATES, "Update rates", "Dev <dev@example.com>")
    change(repo, RATES, "Fix rates", "Dev <dev@example.com>")
    change(repo, UTIL, "WIP", "Dev <dev@example.com>")
    out = facts.file_attrs(index_of(repo), workspace.history(repo), None, org_id=ORG)
    assert out[RATES].get("churn_365d") == 3
    assert all("fix_commits_365d" not in attrs for attrs in out.values())


def test_no_codeowners_or_no_tests_leaves_those_keys_absent(
    remote: tuple[Path, str],
) -> None:
    repo, _ = remote
    out = facts.file_attrs(
        index_of(repo, with_tests=False), workspace.history(repo), None, org_id=ORG
    )
    assert out[RATES].get("churn_365d") == 1
    assert all("owner_teams" not in a and "test_files" not in a for a in out.values())


# ---- history() edge cases (ADR 0005 §6) ----


def _git_dated(repo: Path, *args: str, date: str | None = None) -> None:
    """Run git in the synthetic repo, optionally overriding author/committer date."""
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Dev",
        "GIT_AUTHOR_EMAIL": "dev@example.com",
        "GIT_COMMITTER_NAME": "Dev",
        "GIT_COMMITTER_EMAIL": "dev@example.com",
    }
    if date:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)  # noqa: S603,S607


def test_history_rename_shows_both_paths(remote: tuple[Path, str]) -> None:
    """With --no-renames, a git mv appears as both the old path (delete) and
    new path (add) in the same commit's paths list."""
    repo, _ = remote
    git(repo, "mv", RATES, "app/commission/tariffs.py")
    git(repo, "commit", "-q", "-m", "refactor: rename rates to tariffs")
    log = workspace.history(repo)
    rename = next(c for c in log if c.subject == "refactor: rename rates to tariffs")
    assert RATES in rename.paths
    assert "app/commission/tariffs.py" in rename.paths


def test_history_excludes_commit_older_than_365_days(remote: tuple[Path, str]) -> None:
    """A commit whose committer date is > 365 days ago does not appear in history()."""
    repo, _ = remote
    # First commit is already in remote (recent). Now add one with an old date.
    old_date = (datetime.now(UTC) - timedelta(days=400)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00"
    )
    (repo / "old_file.py").write_text("# old\n")
    git(repo, "add", "-A")
    _git_dated(repo, "commit", "-q", "-m", "feat: very old commit", date=old_date)
    # Then a recent commit on top
    change(repo, UTIL, "feat: recent on top", "Dev <dev@example.com>")
    log = workspace.history(repo)
    subjects = {c.subject for c in log}
    assert "feat: very old commit" not in subjects
    assert "feat: recent on top" in subjects


def test_history_path_with_spaces(remote: tuple[Path, str]) -> None:
    """A file whose path contains spaces is recorded verbatim in Commit.paths."""
    repo, _ = remote
    (repo / "app").mkdir(exist_ok=True)
    (repo / "app" / "my module.py").write_text("# spaces\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "feat: file with space")
    log = workspace.history(repo)
    space_commit = next(c for c in log if c.subject == "feat: file with space")
    assert "app/my module.py" in space_commit.paths


def test_history_path_with_non_ascii(remote: tuple[Path, str]) -> None:
    """A file with non-ASCII characters in its path is recorded verbatim."""
    repo, _ = remote
    (repo / "app").mkdir(exist_ok=True)
    (repo / "app" / "résumé.py").write_text("# non-ascii\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "feat: non-ascii path")
    log = workspace.history(repo)
    non_ascii_commit = next(c for c in log if c.subject == "feat: non-ascii path")
    assert "app/résumé.py" in non_ascii_commit.paths


def test_history_x1e_in_subject_drops_only_that_commit(
    remote: tuple[Path, str],
) -> None:
    """A subject holding \\x1e (the record separator) garbles that one commit; the
    others still come back (the note in workspace.py)."""
    repo, _ = remote
    change(repo, UTIL, "feat: good before", "Dev <dev@example.com>")
    (repo / "x.py").write_text("x\n")
    git(repo, "add", "-A")
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Dev",
        "GIT_AUTHOR_EMAIL": "dev@example.com",
        "GIT_COMMITTER_NAME": "Dev",
        "GIT_COMMITTER_EMAIL": "dev@example.com",
    }
    subprocess.run(
        ["git", "commit", "-q", "-F", "-"],  # noqa: S607
        input=b"fix\x1ebroken",
        cwd=repo,
        env=env,
        capture_output=True,
        check=True,
    )
    subjects = {c.subject for c in workspace.history(repo)}
    assert {"feat: good before", "feat: commission rates"} <= subjects
    assert "fix\x1ebroken" not in subjects


def test_history_works_offline_on_a_blobless_clone(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``--no-renames`` reads trees only: with the remote gone, the log still comes
    back from the blobless clone, and nothing lazily fetches a blob."""
    src, _ = remote
    scripted(src)
    head = git(src, "rev-parse", "HEAD")
    git(src, "config", "uploadpack.allowFilter", "true")  # else file:// clones it all
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    tree = workspace.clone(
        tmp_path, clone_url=f"file://{src}", sha=head, auth_header="Authorization: x"
    )
    missing = git(tree, "rev-list", "--objects", "--all", "--missing=print")
    assert "\n?" in f"\n{missing}"  # older blobs were never fetched: blobless
    shutil.rmtree(src)
    log = workspace.history(tree)
    assert len(log) == 5
    assert {c.subject for c in log} >= {"fix(rates): rounding", "feat: side"}
    assert next(c for c in log if c.subject == "chore: tidy").paths == (UTIL,)


def test_a_commit_repr_shows_no_email() -> None:
    commit = workspace.Commit("fix: x", "Ann Lee", "ann@example.com", ("a.py",))
    assert "ann@example.com" not in repr(commit)


# ---- fix rule boundary (ADR 0005 §6) ----


def test_fix_all_conventional_types_count() -> None:
    """fix:, fix(scope):, fix!:, hotfix:, and revert: all match _FIX."""
    for subject in (
        "fix: net of credits",
        "fix(rates): rounding",
        "fix!: breaking change",
        "hotfix: urgent patch",
        "revert: undo commit",
        'Revert "feat: commission rates"',
    ):
        assert facts._FIX.match(subject), f"expected match: {subject!r}"  # pyright: ignore[reportPrivateUsage]


def test_fix_no_colon_and_fixup_do_not_count() -> None:
    """'Fix typo' (no colon) and 'fixup!' do not match _FIX."""
    for subject in ("Fix typo", "fixup! fix something", "HOTFIX no colon"):
        assert not facts._FIX.match(subject), f"expected no match: {subject!r}"  # pyright: ignore[reportPrivateUsage]


def test_exactly_half_conventional_keeps_fix_key(
    remote: tuple[Path, str],
) -> None:
    """Boundary: exactly half (2 of 4) commits conventional → fix_commits_365d kept.
    The condition is 2 * conventional >= len(log), so the boundary is inclusive."""
    repo, _ = remote  # 1 conventional commit already: "feat: commission rates"
    change(repo, RATES, "fix: second conventional", "Dev <dev@example.com>")
    change(repo, RATES, "Update rates", "Dev <dev@example.com>")  # not conventional
    change(repo, UTIL, "WIP", "Dev <dev@example.com>")  # not conventional
    # 2 of 4 conventional → 2*2 >= 4 → True → key present
    out = facts.file_attrs(index_of(repo), workspace.history(repo), None, org_id=ORG)
    assert "fix_commits_365d" in out[RATES]


# ---- top_authors determinism (ADR 0005 §6) ----


def test_top_authors_tie_is_deterministic(remote: tuple[Path, str]) -> None:
    """When two authors have the same commit count, order is by identity_key (sha256 hex),
    which is a stable, deterministic sort."""
    repo, _ = remote  # dev@example.com has 1 commit on RATES
    # alice also gets 1 commit on RATES → tie
    change(repo, RATES, "feat: alice adds to rates", "Alice <alice@example.com>")
    log = workspace.history(repo)
    out = facts.file_attrs(index_of(repo), log, None, org_id=ORG)
    authors = out[RATES].get("top_authors") or []
    # Both have 1 commit; the lower identity_key comes first (deterministic tiebreak)
    keys = [a["identity_key"] for a in authors]
    assert sorted(keys) == keys


def test_top_authors_email_case_and_spaces_are_one_author(
    remote: tuple[Path, str],
) -> None:
    """Emails that differ only in case or surrounding whitespace resolve to one author."""
    repo, _ = remote
    # ANN@Example.com and ann@example.com (with leading space) → same identity_key
    change(repo, RATES, "fix: a", "Ann Lee <ANN@Example.com>")
    change(repo, RATES, "fix: b", "Ann Lee < ann@example.com >")
    log = workspace.history(repo)
    out = facts.file_attrs(index_of(repo), log, None, org_id=ORG)
    ann_key = facts.identity_key(ORG, "ann@example.com")
    ann_authors = [
        a for a in (out[RATES].get("top_authors") or []) if a["identity_key"] == ann_key
    ]
    assert len(ann_authors) == 1
    assert ann_authors[0]["commits"] == 2


def test_display_name_is_cut_before_any_word_holding_an_at() -> None:
    name = facts._display_name  # pyright: ignore[reportPrivateUsage]
    assert name("Ann Lee") == "Ann Lee"
    assert name("Ann Lee ann@example.com") == "Ann Lee"
    assert name("Ann <ann@example.com> Lee") == "Ann"
    assert name("eve@example.com") == "unknown"
    assert name("  @eve") == "unknown"
