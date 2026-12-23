"""The Linker eval's repos, indexed as the sync does (``core.indexer`` then
``core.codetext``) under ``/tmp``, never in the repo. Third-party code is untrusted data:
PyLyrics is cloned with hooks and submodules off, each tree comes from ``git archive``
through tarfile's ``data`` filter (``evals.code_index.run.export``), and nothing in it is
executed. The commission fixture is copied out first, since the indexer writes beside
the tree it reads."""

import shutil
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from core import codetext, indexer
from core.db.cr_rows import MapNode
from core.db.repos.explorations import MAP_KINDS
from core.indexer import IndexedNode
from evals.code_index.run import export

WORK = Path("/tmp/iq-code-link")  # noqa: S108 - scratch, outside the repo
PYLYRICS_URL = "https://github.com/Techcatchers/PyLyrics-Extractor"
PYLYRICS_SHA = "453686c40b4ef3bbb834dfc94c292bc888717889"
FIXTURE = Path(__file__).parents[1] / "logiq" / "fixtures" / "commission_repo"
E4_REPO = Path("/tmp/iq-bench/erpnext")  # noqa: S108 - E4's clone (evals/code_index)
OBJECTS = {
    "pylyrics": "Techcatchers/PyLyrics-Extractor",
    "commission": "acme/commission",
    "erpnext": "frappe/erpnext",
}


@dataclass(frozen=True)
class Indexed:
    object: str
    commit: str
    text_db: Path
    nodes: tuple[MapNode, ...]
    """The repo map's nodes, as ``explorations.map_nodes`` reads them from Postgres."""


def map_nodes(nodes: list[IndexedNode]) -> tuple[MapNode, ...]:
    """``explorations.map_nodes`` over the indexer's records: non-test code files (no
    JSON) and their classes, functions and methods, by path and line."""
    kept = [
        n
        for n in nodes
        if not n.is_test
        and (
            (n.kind == "file" and not n.path.endswith(".json"))
            or (n.kind == "symbol" and n.symbol_kind in MAP_KINDS)
        )
    ]
    kept.sort(key=lambda n: (n.path, n.start_line, n.ref))
    return tuple(
        MapNode(
            path=n.path,
            ref=n.ref if n.kind == "symbol" else None,
            symbol_kind=n.symbol_kind,
            signature=n.signature,
            docstring=n.docstring,
        )
        for n in kept
    )


def _git(*args: str) -> None:
    git = shutil.which("git") or "git"
    safe = ["-c", "core.hooksPath=/dev/null", "-c", "submodule.recurse=false"]
    subprocess.run([git, *safe, *args], check=True, capture_output=True)  # noqa: S603 - fixed argv, no shell


def _index(tree: Path, repo: str, commit: str, home: Path) -> Indexed:
    found = indexer.index(tree)
    db = home / "text.db"
    codetext.build(tree, db, found.nodes)
    return Indexed(repo, commit, db, map_nodes(found.nodes))


def _fresh(home: Path) -> Path:
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    return home


@cache
def pylyrics(work: Path = WORK) -> Indexed:
    clone = work / "pylyrics-src"
    if not (clone / ".git").is_dir():
        clone.parent.mkdir(parents=True, exist_ok=True)
        _git("clone", "-q", "--no-recurse-submodules", PYLYRICS_URL, str(clone))
    home = _fresh(work / "pylyrics")
    tree = export(clone, PYLYRICS_SHA, home / "tree")
    return _index(tree, OBJECTS["pylyrics"], PYLYRICS_SHA, home)


@cache
def commission(work: Path = WORK) -> Indexed:
    home = _fresh(work / "commission")
    tree = home / "tree"
    shutil.copytree(FIXTURE, tree)
    return _index(tree, OBJECTS["commission"], "f" * 40, home)


@cache
def erpnext(base_commit: str, work: Path = WORK) -> Indexed:
    home = _fresh(work / f"erpnext-{base_commit[:10]}")
    tree = export(E4_REPO, base_commit, home / "tree")
    return _index(tree, OBJECTS["erpnext"], base_commit, home)
