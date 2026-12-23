"""The risk facts of ADR 0005 §6, as raw counts: pure functions over the git log, the
CODEOWNERS text and the index. Never scores: ``core/risk`` normalises them.

**Absent means the key is missing,** never 0 or None. Raw author emails are read here
and never returned: an author is its ``identity_key``.

Here ``top_authors`` carries ``identity_key`` and ``display_name``; the sync
(``core.integrations.indexing``) matches them to people, stores ``code_author`` rows,
swaps in their IDs and adds ``measured_at`` and ``commit``. ``owner_teams`` is
CODEOWNERS only: ``repos/graph.impact_facts`` adds the owning authors at read.
"""

import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from typing import TypedDict

from core.indexer import Index
from core.workspace import Commit

TOP_AUTHORS = 3
_CONVENTIONAL = re.compile(r"^[a-z]+(\([^)]*\))?!?: \S", re.IGNORECASE)
_FIX = re.compile(r'^((fix|hotfix|revert)(\([^)]*\))?!?: \S|Revert ")', re.IGNORECASE)
"""A Conventional Commits fix, hotfix or revert, or the subject ``git revert`` writes."""
_CALLABLE = {"function", "method"}
_WILD = {
    "/**/": "/(?:.*/)?",
    "**/": "(?:.*/)?",
    "/**": "/.*",
    "**": ".*",
    "*": "[^/]*",
    "?": "[^/]",
}
_TOKEN = re.compile(r"/\*\*/|\*\*/|/\*\*|\*\*|\*|\?|\\.|.")
"""A wildcard, a backslash-escaped character (``path\\ with\\ spaces``), or one literal."""


class Author(TypedDict):
    identity_key: str
    display_name: str
    commits: int


class FileAttrs(TypedDict, total=False):
    churn_365d: int
    fix_commits_365d: int
    owner_teams: list[str]
    top_authors: list[Author]
    test_files: list[str]


class SymbolAttrs(TypedDict, total=False):
    call_sites: int


def identity_key(org_id: str, email: str) -> str:
    """sha256 of the org ID and the trimmed, lowercased email (§6's ``code_author``)."""
    return hashlib.sha256(f"{org_id}:{email.strip().lower()}".encode()).hexdigest()


def _glob(pattern: str) -> re.Pattern[str]:
    """One CODEOWNERS pattern (gitignore syntax): a leading or inner ``/`` anchors it at
    the root, a trailing ``/`` means everything under a directory, and a wildcard last
    segment (``docs/*``) doesn't reach into subdirectories. ``\\`` escapes the next
    character."""
    anchored = "/" in pattern.rstrip("/")
    tokens: list[str] = _TOKEN.findall(pattern.strip("/"))
    body = "".join(
        _WILD.get(tok) or re.escape(tok.removeprefix("\\")) for tok in tokens
    )
    last = pattern.rstrip("/").rpartition("/")[2]
    if pattern.endswith("/"):
        tail = "/.*"
    elif "*" in last or "?" in last:
        tail = ""
    else:
        tail = "(?:/.*)?"
    return re.compile(("" if anchored else "(?:.*/)?") + body + tail)


def _rules(codeowners: str) -> list[tuple[re.Pattern[str], list[str]]]:
    """``(pattern, owners)`` per rule, in file order. Email owners are dropped: they are
    personal data, and §6 wants teams or logins."""
    rules: list[tuple[re.Pattern[str], list[str]]] = []
    for line in codeowners.splitlines():
        words = re.split(r"(?<!\\)\s+", line.split("#", 1)[0].strip())
        if words[0] and not words[0].startswith("!"):  # CODEOWNERS has no negation
            owners = [w.removeprefix("@") for w in words[1:] if w.startswith("@")]
            rules.append((_glob(words[0]), owners))
    return rules


def _owners(rules: list[tuple[re.Pattern[str], list[str]]], path: str) -> list[str]:
    """The last matching rule's teams, else its sorted logins; [] when none matches."""
    nobody: list[str] = []
    owners = next((o for rx, o in reversed(rules) if rx.fullmatch(path)), nobody)
    return sorted(o for o in owners if "/" in o) or sorted(owners)


def _display_name(name: str) -> str:
    """git's name, cut before the first word holding an ``@``: never an email."""
    if "@" not in name:
        return name
    words = name.split()
    kept = " ".join(words[: next(i for i, w in enumerate(words) if "@" in w)])
    return kept.strip() or "unknown"


def _authors(org_id: str, commits: list[Commit]) -> list[Author]:
    """The ``TOP_AUTHORS`` with the most commits; each one's name is its newest."""
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for c in commits:
        key = identity_key(org_id, c.author_email)
        counts[key] += 1
        names.setdefault(key, _display_name(c.author_name))
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_AUTHORS]
    return [Author(identity_key=k, display_name=names[k], commits=n) for k, n in ranked]


def _test_files(index: Index) -> dict[str, set[str]] | None:
    """Per file, the test files with an ``imports`` or ``calls`` edge into it; ``None``
    when the repo has no test file."""
    if not any(n.is_test for n in index.nodes if n.kind == "file"):
        return None
    path = {n.ref: n.path for n in index.nodes}
    test = {n.ref for n in index.nodes if n.is_test}
    out: defaultdict[str, set[str]] = defaultdict(set)
    for e in index.edges:
        src, dst = path.get(e.src), path.get(e.dst)
        if e.kind in {"imports", "calls"} and e.src in test and dst and src != dst:
            out[dst].add(path[e.src])
    return out


def file_attrs(
    index: Index, log: Sequence[Commit], codeowners: str | None, *, org_id: str
) -> dict[str, FileAttrs]:
    """Every indexed file's attrs, by path.

    Args:
        index: The checkout's index.
        log: :func:`core.workspace.history` of the same checkout.
        codeowners: The first CODEOWNERS found at ``Checkout.owners_paths``, or ``None``.
        org_id: Salts each author's ``identity_key``.
    """
    by_path: defaultdict[str, list[Commit]] = defaultdict(list)
    for c in log:
        for p in set(c.paths):
            by_path[p].append(c)
    conventional = sum(1 for c in log if _CONVENTIONAL.match(c.subject))
    count_fixes = bool(log) and 2 * conventional >= len(log)
    rules = _rules(codeowners) if codeowners is not None else []
    tests = _test_files(index)
    out: dict[str, FileAttrs] = {}
    for node in index.nodes:
        if node.kind != "file":
            continue
        commits = by_path.get(node.path, [])
        attrs = FileAttrs(
            churn_365d=len(commits), top_authors=_authors(org_id, commits)
        )
        if count_fixes:
            attrs["fix_commits_365d"] = sum(1 for c in commits if _FIX.match(c.subject))
        if owners := _owners(rules, node.path):
            attrs["owner_teams"] = owners
        if tests is not None:
            attrs["test_files"] = sorted(tests.get(node.path, ()))
        out[node.path] = attrs
    return out


def symbol_attrs(index: Index) -> dict[str, SymbolAttrs]:
    """Every function's and method's ``call_sites`` (incoming ``calls`` edges from code,
    not tests: reach in production), by ref. Other symbols get no key."""
    test = {n.ref for n in index.nodes if n.is_test}
    fan_in = Counter(
        e.dst for e in index.edges if e.kind == "calls" and e.src not in test
    )
    return {
        n.ref: SymbolAttrs(call_sites=fan_in[n.ref])
        for n in index.nodes
        if n.kind == "symbol" and n.symbol_kind in _CALLABLE
    }
