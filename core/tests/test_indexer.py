"""core.indexer: CodeGraph over a checkout, read into our records."""

import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

from core import indexer

CODEGRAPH = Path.home() / ".local/bin/codegraph"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/x.py", True),
        ("a/__tests__/x.js", True),
        ("spec/x.rb", True),
        ("a/test_x.py", True),
        ("a/x_test.go", True),
        ("a/x.test.ts", True),
        ("a/x.spec.js", True),
        ("conftest.py", True),
        ("a/latest.py", False),
        ("a/contest/x.py", False),
        ("a/x.py", False),
    ],
)
def test_is_test(path: str, expected: bool) -> None:
    assert indexer.is_test(path) is expected


def test_index_fails_without_codegraph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(indexer.IndexerError, match="not on the PATH"):
        indexer.index(tmp_path)


def test_planted_codegraph_deleted_even_when_codegraph_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repo's own ``.codegraph/`` is deleted before the run, even when codegraph is absent."""
    monkeypatch.setenv("PATH", str(tmp_path))  # no codegraph on this PATH
    dot = tmp_path / ".codegraph"
    dot.mkdir()
    (dot / "codegraph.db").write_text("planted: must not be read")
    with pytest.raises(indexer.IndexerError):
        indexer.index(tmp_path)
    assert not dot.exists(), ".codegraph/ was not deleted before the run"


@pytest.mark.skipif(not CODEGRAPH.exists(), reason="codegraph is not installed")
def test_index_with_codegraph(
    remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    tree, _ = remote
    monkeypatch.setenv("PATH", f"{CODEGRAPH.parent}:{os.environ['PATH']}")
    (tree / ".codegraph").mkdir()  # a committed index is never read
    (tree / ".codegraph" / "codegraph.db").write_text("planted")

    out = indexer.index(tree)

    assert not (tree / ".codegraph").exists()
    by_ref = {n.ref: n for n in out.nodes}
    rates = by_ref["app/commission/rates.py#net_of_credits"]
    assert (rates.symbol_kind, rates.start_line, rates.end_line) == ("function", 9, 13)
    assert by_ref["tests/test_net_of_credits.py"].is_test
    assert not any(n.path.endswith(".json") for n in out.nodes)
    edges = {(e.src, e.dst, e.kind) for e in out.edges}
    compute = "app/commission/payout.py#Payout::compute"
    assert (compute, "app/commission/rates.py#net_of_credits", "calls") in edges
    assert ("app/commission/payout.py#Payout", compute, "contains") in edges


def _fake_codegraph(
    monkeypatch: pytest.MonkeyPatch,
    nodes: list[tuple[object, ...]],
    edges: list[tuple[object, ...]],
) -> None:
    """Stand in for `codegraph init`: write a minimal codegraph.db into the tree."""

    def run(tree: Path) -> None:
        (tree / ".codegraph").mkdir()
        con = sqlite3.connect(tree / ".codegraph" / "codegraph.db")
        con.executescript(
            "CREATE TABLE nodes(id, kind, name, qualified_name, file_path, start_line,"
            " end_line, signature, docstring, language);"
            "CREATE TABLE edges(source, target, kind, metadata);"
        )
        con.executemany("INSERT INTO nodes VALUES (?,?,?,?,?,?,?,?,?,?)", nodes)
        con.executemany("INSERT INTO edges VALUES (?,?,?,?)", edges)
        con.commit()
        con.close()

    monkeypatch.setattr(indexer, "_run", run)


def _file(nid: str, path: str) -> tuple[object, ...]:
    return (nid, "file", path, path, path, 1, 9, None, None, "python")


def test_a_path_outside_the_tree_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_codegraph(monkeypatch, [_file("f1", "../etc/x.py")], [])
    with pytest.raises(indexer.IndexerError, match="outside the tree"):
        indexer.index(tmp_path)
    assert not (tmp_path / ".codegraph").exists()


def test_metadata_that_is_not_an_object_is_no_guess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nodes = [_file("f1", "a.py"), _file("f2", "b.py")]
    _fake_codegraph(monkeypatch, nodes, [("f1", "f2", "imports", "[1]")])
    out = indexer.index(tmp_path)
    assert out.edges == [indexer.IndexedEdge("a.py", "b.py", "imports", False)]


def test_an_unreadable_database_is_an_indexer_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(tree: Path) -> None:
        (tree / ".codegraph").mkdir()
        (tree / ".codegraph" / "codegraph.db").write_text("not a database")

    monkeypatch.setattr(indexer, "_run", run)
    with pytest.raises(indexer.IndexerError, match="unreadable"):
        indexer.index(tmp_path)


def test_a_hung_codegraph_times_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def hang(argv: list[str], **kw: object) -> None:
        raise subprocess.TimeoutExpired(argv, indexer.TIMEOUT_S)

    def which(_: str) -> str:
        return "/bin/codegraph"

    monkeypatch.setattr(indexer.shutil, "which", which)
    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(indexer.IndexerError, match="timed out"):
        indexer.index(tmp_path)
