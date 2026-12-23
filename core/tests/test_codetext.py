"""core.codetext: what text.db holds, each file's kind, and the per-sync counts."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from core import codetext
from core.tests.conftest import ast_nodes


def test_terms_split_identifiers_like_the_bench() -> None:
    assert codetext.terms("netOfCredits customer_credit HTTPServer x") == [
        "net",
        "credits",
        "customer",
        "credit",
        "http",
        "server",
    ]


def _assert_contents(con: sqlite3.Connection, tree: Path) -> None:
    kinds = dict(con.execute("SELECT path, kind FROM file"))
    assert kinds == {
        "app/commission/payout.py": "code",
        "app/commission/rates.py": "code",
        "app/util.py": "code",
        "tests/test_net_of_credits.py": "test",
        "app/doctype/sales_commission/sales_commission.json": "data_model",
    }
    text = con.execute("SELECT text FROM file WHERE path = 'app/util.py'").fetchone()[0]
    assert text == (tree / "app/util.py").read_text()  # the original, for slices
    refs = {r for (r,) in con.execute("SELECT node_ref FROM symbol_fts")}
    assert "app/commission/payout.py#Payout::compute" in refs
    assert not any(r.endswith(".json") for r in refs)  # data models are never symbols
    assert not any(r.startswith("tests/") for r in refs)  # nor test functions
    # tests and JSON never enter the code tables' statistics
    code = {p for (p,) in con.execute("SELECT path FROM file_fts")}
    assert code == {
        "app/commission/payout.py",
        "app/commission/rates.py",
        "app/util.py",
    }
    models = [p for (p,) in con.execute("SELECT path FROM model_fts")]
    assert models == ["app/doctype/sales_commission/sales_commission.json"]


def test_build_kinds_and_counts(remote: tuple[Path, str]) -> None:
    tree, _ = remote
    db = tree.parent / "text.db"
    counts = codetext.build(tree, db, ast_nodes(tree))

    # big.json is over the 256 KB cap; a fixture and test_records.json are excluded
    assert counts == {
        "code": 3,
        "test": 1,
        "data_model": 1,
        "excluded": 2,
        "too_large": 1,
    }
    assert not db.with_name("text.db.tmp").exists()
    with closing(sqlite3.connect(db)) as con:
        _assert_contents(con, tree)


def test_rebuild_replaces_the_old_index(remote: tuple[Path, str]) -> None:
    tree, _ = remote
    db = tree.parent / "text.db"
    codetext.build(tree, db, ast_nodes(tree))
    assert codetext.build(tree, db, [])["code"] == 0  # no file nodes, no code
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT count(*) FROM symbol_fts").fetchone() == (0,)


def test_binary_and_symlinked_files_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "bin.py").write_bytes(b"x = 1\0")
    (tmp_path / "link.py").symlink_to(tmp_path / "bin.py")
    nodes = [
        codetext.IndexedNode(p, "file", p, None, p, 1, 1, None, None, "python", False)
        for p in ("bin.py", "link.py", "gone.py")
    ]
    counts = codetext.build(tmp_path, tmp_path / "text.db", nodes)
    assert counts["too_large"] == 3
    assert counts["code"] == 0


# ---------------------------------------------------------------------------
# ADR 0005 §3 hostile-input and boundary cases
# ---------------------------------------------------------------------------


def _node(path: str, is_test: bool = False) -> codetext.IndexedNode:
    return codetext.IndexedNode(
        path, "file", path, None, path, 1, 1, None, None, "python", is_test
    )


def test_non_utf8_file_included_with_replacement(tmp_path: Path) -> None:
    """A file with invalid UTF-8 bytes but no NUL is decoded with errors='replace' and indexed."""
    p = tmp_path / "bad.py"
    p.write_bytes(b"x = \xff\xfe1\n")  # invalid UTF-8, no NUL
    counts = codetext.build(tmp_path, tmp_path / "text.db", [_node("bad.py")])
    assert counts["code"] == 1
    assert counts["too_large"] == 0


def test_data_model_cap_boundary(tmp_path: Path) -> None:
    """255 KB (< 256 KB cap) is included; 257 KB is excluded as too_large."""
    under = tmp_path / "schemas" / "under.schema.json"
    over = tmp_path / "schemas" / "over.schema.json"
    under.parent.mkdir(parents=True)
    under.write_bytes(b"x" * (255 << 10))
    over.write_bytes(b"x" * (257 << 10))
    counts = codetext.build(tmp_path, tmp_path / "text.db", [])
    assert counts["data_model"] == 1
    assert counts["too_large"] == 1


def test_code_file_cap_boundary(tmp_path: Path) -> None:
    """1 MB - 1 byte (< 1 MB cap) is included; 1 MB + 1 byte is excluded as too_large."""
    under = tmp_path / "small.py"
    over = tmp_path / "big.py"
    under.write_bytes(b"x" * ((1 << 20) - 1))
    over.write_bytes(b"x" * ((1 << 20) + 1))
    counts = codetext.build(
        tmp_path, tmp_path / "text.db", [_node("small.py"), _node("big.py")]
    )
    assert counts["code"] == 1
    assert counts["too_large"] == 1


def test_fts5_query_syntax_in_terms_no_raise_or_inject(tmp_path: Path) -> None:
    """FTS5 operators/syntax in input query must not raise or cause unexpected results."""
    (tmp_path / "app.py").write_bytes(b"def foo(): pass\n")
    db = tmp_path / "text.db"
    codetext.build(tmp_path, db, [_node("app.py")])
    with closing(codetext.TextIndex(db)) as ix:
        # these would be FTS5 syntax errors if not properly escaped
        for bad_query in [
            '"NEAR*-:foo"',
            "NEAR(a b)",
            "*term",
            '"unclosed',
            "NOT AND OR",
        ]:
            words = codetext.terms(bad_query)
            # terms() strips all non-word chars; words may be empty → guard applies
            result = ix.files(words, 10)
            assert isinstance(result, list)  # no exception raised


def test_empty_repo_gives_zero_code_counts(tmp_path: Path) -> None:
    """No code files and no JSON → all counts are 0."""
    counts = codetext.build(tmp_path, tmp_path / "text.db", [])
    assert counts == {
        "code": 0,
        "test": 0,
        "data_model": 0,
        "excluded": 0,
        "too_large": 0,
    }


def test_data_model_latest_and_attestation_dirs_included(tmp_path: Path) -> None:
    """``latest/`` and ``attestation/`` are not test-like, so their schema JSONs are indexed."""
    (tmp_path / "latest").mkdir()
    (tmp_path / "attestation").mkdir()
    (tmp_path / "latest" / "v1.schema.json").write_bytes(b'{"x": 1}')
    (tmp_path / "attestation" / "claim.schema.json").write_bytes(b'{"y": 2}')
    counts = codetext.build(tmp_path, tmp_path / "text.db", [])
    assert counts["data_model"] == 2
    assert counts["excluded"] == 0


def test_data_model_unit_tests_dir_excluded(tmp_path: Path) -> None:
    """Paths with a ``unit-tests`` or ``unit_tests`` segment are excluded by the test-word rule."""
    for d in ("unit-tests", "unit_tests"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "x.schema.json").write_bytes(b'{"z": 1}')
    counts = codetext.build(tmp_path, tmp_path / "text.db", [])
    assert counts["data_model"] == 0
    assert counts["excluded"] == 2


def test_data_model_test_records_json_excluded(tmp_path: Path) -> None:
    """``**/test_records.json`` is in DATA_MODEL_EXCLUDE and must not be indexed."""
    d = tmp_path / "app" / "doctype" / "sales_commission"
    d.mkdir(parents=True)
    (d / "test_records.json").write_bytes(b'[{"x": 1}]')
    # match the include pattern **/doctype/*/*.json
    counts = codetext.build(tmp_path, tmp_path / "text.db", [])
    assert counts["data_model"] == 0
    assert counts["excluded"] == 1


def test_rebuild_tmp_not_left_on_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If build raises, text.db is unchanged (atomic) and no .tmp is left beside it."""
    db = tmp_path / "text.db"
    (tmp_path / "a.py").write_bytes(b"x = 1\n")
    codetext.build(tmp_path, db, [_node("a.py")])
    old_text = db.read_bytes()

    real_connect = sqlite3.connect
    calls = {"n": 0}

    def boom(path: Path) -> sqlite3.Connection:
        calls["n"] += 1
        con = real_connect(path)  # build() connects once, to text.db.tmp
        if calls["n"] == 1:
            con.close()  # the .tmp file exists now; don't leak the handle
            raise RuntimeError("simulated mid-build failure")
        return con

    monkeypatch.setattr(sqlite3, "connect", boom)
    with pytest.raises(RuntimeError, match="simulated"):
        codetext.build(tmp_path, db, [_node("a.py")])

    assert db.read_bytes() == old_text
    assert not db.with_name("text.db.tmp").exists()


def test_match_keeps_repeated_words() -> None:
    assert codetext.match(["net", "credit", "net"]) == '"net" OR "credit" OR "net"'


def test_a_json_file_node_is_never_counted_as_code(tmp_path: Path) -> None:
    d = tmp_path / "schemas"
    d.mkdir()
    (d / "deal.json").write_text('{"x": 1}')
    counts = codetext.build(
        tmp_path, tmp_path / "text.db", [_node("schemas/deal.json")]
    )
    assert (counts["code"], counts["data_model"]) == (0, 1)


def test_a_path_outside_the_tree_is_never_read(tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    (tmp_path / "outside.py").write_text("secret = 1\n")
    counts = codetext.build(tree, tmp_path / "text.db", [_node("../outside.py")])
    assert (counts["code"], counts["too_large"]) == (0, 1)


# -- ADR 0016 §1: the README, the vocabulary and files under a directory ----------


def test_the_root_readme_is_stored_but_never_counted_or_searched(
    tmp_path: Path,
) -> None:
    (tmp_path / "lyrics.py").write_text("def search(song): ...\n")
    (tmp_path / "README.md").write_text("Find the lyrics of any song. " * 400)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "README.md").write_text("not the root one")
    db = tmp_path / "text.db"
    counts = codetext.build(tmp_path, db, [_node("lyrics.py")])
    assert counts["code"] == 1
    assert "doc" not in counts
    with closing(sqlite3.connect(db)) as con:
        kinds = dict(con.execute("SELECT path, kind FROM file"))
        fts = {p for (p,) in con.execute("SELECT path FROM file_fts")}
    assert kinds == {"lyrics.py": "code", "README.md": "doc"}
    assert fts == {"lyrics.py"}  # the word statistics don't move
    with closing(codetext.TextIndex(db)) as ix:
        head = ix.readme(4096)
        assert head is not None
        assert len(head) == 4096
        assert head.startswith("Find the lyrics")
        assert ix.files(["find"], 10) == []  # README words rank nothing


def test_no_readme_and_an_older_index_read_as_none(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n")
    db = tmp_path / "text.db"
    codetext.build(tmp_path, db, [_node("a.py")])
    with closing(codetext.TextIndex(db)) as ix:
        assert ix.readme(4096) is None


def test_vocabulary_holds_the_code_words_only(tmp_path: Path) -> None:
    (tmp_path / "lyrics.py").write_text(
        "def get_lyrics(song_name):\n    return scrape(song_name)\n"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("def test_retrieval(): ...\n")
    (tmp_path / "README.md").write_text("retrieval by llm")
    nodes = [
        _node("lyrics.py"),
        _node("tests/test_x.py", is_test=True),
        codetext.IndexedNode(
            "lyrics.py#get_lyrics",
            "symbol",
            "get_lyrics",
            "function",
            "lyrics.py",
            1,
            2,
            "(song_name)",
            None,
            "python",
            False,
        ),
    ]
    db = tmp_path / "text.db"
    codetext.build(tmp_path, db, nodes)
    with closing(codetext.TextIndex(db)) as ix:
        found = ix.vocabulary(["lyrics", "scrape", "retrieval", "llm", "song"])
        assert found == {"lyrics", "scrape", "song"}  # tests and the README don't count
        assert ix.vocabulary([]) == set()
        assert ix.vocabulary(["song"]) == {"song"}  # a second call reuses the view


def test_files_under_a_directory(tmp_path: Path) -> None:
    for path in ("sales/order.py", "sales/invoice.py", "salesman.py", "buy/order.py"):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text("def order(): ...\n")
    db = tmp_path / "text.db"
    nodes = [_node(p) for p in ("sales/order.py", "salesman.py", "buy/order.py")]
    codetext.build(tmp_path, db, [*nodes, _node("sales/invoice.py")])
    with closing(codetext.TextIndex(db)) as ix:
        under = [f.path for f in ix.files(["order"], 10, under="sales/")]
        assert sorted(under) == ["sales/invoice.py", "sales/order.py"]  # no salesman
        assert [f.path for f in ix.files(["order"], 10, under="sales")] == under
        assert ix.files([], 10, under="sales") == []
