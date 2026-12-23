"""core.knowledge.repo_map (ADR 0016 §1): the tiers, the entries, the README, what never
goes in, and how a checked ref resolves."""

from pathlib import Path

from core.db.cr_rows import MapNode
from core.knowledge import repo_map
from core.knowledge.repo_map import render, resolve

FIXTURE = Path(__file__).parents[2] / "evals/logiq/fixtures/commission_repo"


def _file(path: str) -> MapNode:
    return MapNode(
        path=path, ref=None, symbol_kind=None, signature=None, docstring=None
    )


def _fn(path: str, name: str, sig: str = "()", doc: str | None = None) -> MapNode:
    kind = "method" if "::" in name else "function"
    return MapNode(
        path=path, ref=f"{path}#{name}", symbol_kind=kind, signature=sig, docstring=doc
    )


def _cls(path: str, name: str) -> MapNode:
    return MapNode(
        path=path,
        ref=f"{path}#{name}",
        symbol_kind="class",
        signature=None,
        docstring=None,
    )


LYRICS = [
    _file("lyrics_extractor/lyrics.py"),
    _cls("lyrics_extractor/lyrics.py", "SongLyrics"),
    _fn(
        "lyrics_extractor/lyrics.py",
        "SongLyrics::get_lyrics",
        "(self, song_name: str) -> dict",
        "Find a song's lyrics.\nLonger text that never goes in.",
    ),
    _fn("lyrics_extractor/lyrics.py", "SongLyrics::__handle_search_request"),
    _file("setup.py"),
]


def test_a_small_repo_gets_the_full_tier_with_docstrings_and_the_readme() -> None:
    got = render("o/lyrics", "abc", LYRICS, "# PyLyrics\nFind lyrics.", 96_000)
    assert got.tier == "full"
    assert got.text.startswith("README (start):\n# PyLyrics\nFind lyrics.\n")
    assert (
        "  lyrics_extractor/lyrics.py#SongLyrics::get_lyrics(self, song_name: str)"
        " -> dict — Find a song's lyrics." in got.text
    )
    assert "Longer text" not in got.text  # the docstring's first line only
    assert "  lyrics_extractor/lyrics.py#SongLyrics\n" in got.text  # a class, no sig
    assert got.entries == {
        "lyrics_extractor/lyrics.py",
        "lyrics_extractor/lyrics.py#SongLyrics",
        "lyrics_extractor/lyrics.py#SongLyrics::get_lyrics",
        "lyrics_extractor/lyrics.py#SongLyrics::__handle_search_request",
        "setup.py",
    }


def test_a_docstring_line_is_capped() -> None:
    long = _fn("a.py", "f", doc="x" * 500)
    got = render("o/r", "c", [_file("a.py"), long], None, 96_000)
    assert "— " + "x" * repo_map.DOC_CHARS + "\n" in got.text + "\n"
    assert "x" * (repo_map.DOC_CHARS + 1) not in got.text


def test_the_tiers_step_down_as_the_budget_shrinks() -> None:
    full = render("o/r", "c", LYRICS, None, 96_000)
    symbols = render("o/r", "c", LYRICS, None, len(full.text) - 1)
    assert symbols.tier == "symbols"
    assert "—" not in symbols.text
    files = render("o/r", "c", LYRICS, None, len(symbols.text) - 1)
    assert files.tier == "files"
    assert files.text == "lyrics_extractor/lyrics.py\nsetup.py"
    assert files.entries == {"lyrics_extractor/lyrics.py", "setup.py"}
    dirs = render("o/r", "c", LYRICS, None, len(files.text) - 1)
    assert dirs.tier == "dirs"
    assert dirs.text == "lyrics_extractor/ (1 files)"
    assert dirs.entries == {"lyrics_extractor/"}


def test_a_large_tree_gets_directories_as_deep_as_fit() -> None:
    nodes = [
        _file(f"erp/{m}/doctype/{d}/{d}.py")
        for m in ("selling", "buying", "accounts", "stock")
        for d in (f"doc_{i}" for i in range(400))
    ]
    nodes += [_fn(n.path, f"Doc{i}::validate") for i, n in enumerate(nodes)]
    got = render("o/erp", "c", nodes, None, 4_000)
    assert got.tier == "dirs"
    assert len(got.text) <= 4_000
    assert "erp/selling/doctype/ (400 files)" in got.text
    assert "erp/selling/doctype/doc_1/" not in got.entries  # too deep to fit
    assert got.entries <= {ln.partition(" (")[0] for ln in got.text.splitlines()}


def test_when_even_the_top_directories_dont_fit_whole_lines_are_cut() -> None:
    nodes = [_file(f"d{i:03}/a.py") for i in range(200)]
    got = render("o/r", "c", nodes, None, 100)
    assert got.tier == "dirs"
    assert len(got.text) <= 100
    assert got.entries == {ln.partition(" (")[0] for ln in got.text.splitlines()}


def test_the_fixture_repo_fits_the_full_tier() -> None:
    nodes: list[MapNode] = []
    for f in sorted((FIXTURE / "commission").glob("*.py")):
        path = f.relative_to(FIXTURE).as_posix()
        nodes.append(_file(path))
        nodes += [
            _fn(path, line.split("def ", 1)[1].split("(")[0])
            for line in f.read_text().splitlines()
            if line.startswith("def ")
        ]
    got = render("acme/commission", "c", nodes, None, repo_map.MAP_CHARS)
    assert got.tier == "full"
    assert "commission/credits.py" in got.entries


def test_refs_are_normalised_then_checked_against_what_was_sent() -> None:
    got = render("o/r", "c", LYRICS, None, 96_000)
    ref = "lyrics_extractor/lyrics.py#SongLyrics::get_lyrics"
    assert repo_map.entry(got, ref) == ref
    assert repo_map.entry(got, f"{ref}(self, song_name: str) -> dict") == ref
    assert repo_map.entry(got, f" {ref} — Find a song's lyrics.") == ref
    assert repo_map.entry(got, "lyrics_extractor/lyrics.py#SongLyrics::search") is None
    dirs = render("o/r", "c", LYRICS, None, 30)
    assert repo_map.entry(dirs, "lyrics_extractor") == "lyrics_extractor/"
    assert repo_map.entry(dirs, "lyrics_extractor/lyrics.py") is None  # not sent


def test_resolve_keeps_functions_files_and_directories_apart() -> None:
    got = render("o/r", "c", LYRICS, None, 96_000)
    found = resolve(
        got,
        [
            "lyrics_extractor/lyrics.py#SongLyrics::get_lyrics",
            "lyrics_extractor/lyrics.py#SongLyrics",  # a class: its file
            "setup.py",
            "lyrics_extractor/",
            "setup.py",
        ],
    )
    assert found.functions == ["lyrics_extractor/lyrics.py#SongLyrics::get_lyrics"]
    assert found.files == ["lyrics_extractor/lyrics.py", "setup.py"]
    assert found.dirs == ["lyrics_extractor/"]
