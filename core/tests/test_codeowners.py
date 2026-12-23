"""The CODEOWNERS matcher of ADR 0005 §6: gitignore syntax, the last match wins."""

from core import facts


def test_codeowners_star_matches_all() -> None:
    """'*' matches any path at any depth."""
    rx = facts._glob("*")  # pyright: ignore[reportPrivateUsage]
    assert rx.fullmatch("README.md")
    assert rx.fullmatch("app/file.py")
    assert rx.fullmatch("a/b/c.txt")


def test_codeowners_anchored_vs_unanchored_dir() -> None:
    """/docs/ anchors at the root; docs/ matches the segment at any depth."""
    anchored = facts._glob("/docs/")  # pyright: ignore[reportPrivateUsage]
    unanchored = facts._glob("docs/")  # pyright: ignore[reportPrivateUsage]
    assert anchored.fullmatch("docs/api.md")
    assert not anchored.fullmatch("app/docs/api.md")
    assert unanchored.fullmatch("docs/api.md")
    assert unanchored.fullmatch("app/docs/api.md")


def test_codeowners_doublestar_prefix() -> None:
    """'**/logs' matches a segment named 'logs' at any depth including nested files."""
    rx = facts._glob("**/logs")  # pyright: ignore[reportPrivateUsage]
    assert rx.fullmatch("logs")
    assert rx.fullmatch("a/logs")
    assert rx.fullmatch("a/b/logs")
    assert rx.fullmatch("a/logs/file.txt")
    assert not rx.fullmatch("a/not-logs")


def test_codeowners_star_extension_matches_anywhere() -> None:
    """'*.js' matches .js files in any directory."""
    rx = facts._glob("*.js")  # pyright: ignore[reportPrivateUsage]
    assert rx.fullmatch("foo.js")
    assert rx.fullmatch("src/foo.js")
    assert not rx.fullmatch("foo.jsx")


def test_codeowners_apps_dir_vs_star_glob() -> None:
    """'apps/' is unanchored and matches content anywhere; 'apps/*' is anchored."""
    rx_dir = facts._glob("apps/")  # pyright: ignore[reportPrivateUsage]
    rx_glob = facts._glob("apps/*")  # pyright: ignore[reportPrivateUsage]
    assert rx_dir.fullmatch("apps/foo")
    assert rx_dir.fullmatch("apps/foo/bar")
    assert rx_dir.fullmatch("sub/apps/foo")
    assert rx_glob.fullmatch("apps/foo")
    assert not rx_glob.fullmatch("apps/foo/bar")  # doesn't cross into subdirs
    assert not rx_glob.fullmatch("sub/apps/foo")  # anchored


def test_codeowners_blank_and_comment_lines_are_ignored() -> None:
    """Blank lines and comment-only lines create no ownership rules."""
    rules = facts._rules("# comment\n\n   \n* @owner\n")  # pyright: ignore[reportPrivateUsage]
    assert len(rules) == 1  # only the '*' rule


def test_codeowners_no_owners_unowns_path() -> None:
    """The last matching rule with no owners means 'owner_teams' is absent for that path."""
    codeowners = "* @default-owner\n*.md\n"
    rules = facts._rules(codeowners)  # pyright: ignore[reportPrivateUsage]
    owners = facts._owners(rules, "README.md")  # pyright: ignore[reportPrivateUsage]
    # last match has empty owners → key will be absent in file_attrs
    assert owners == []


def test_codeowners_last_match_wins() -> None:
    """The last CODEOWNERS pattern that matches determines the owner, not the first."""
    codeowners = "* @first-team\n* @last-team\n"
    rules = facts._rules(codeowners)  # pyright: ignore[reportPrivateUsage]
    owners = facts._owners(rules, "any/file.py")  # pyright: ignore[reportPrivateUsage]
    assert owners == ["last-team"]


def test_codeowners_escaped_spaces_match_the_path() -> None:
    """``path\\ with\\ spaces`` is one pattern, for the path ``path with spaces``."""
    rx = facts._glob("path\\ with\\ spaces")  # pyright: ignore[reportPrivateUsage]
    assert rx.fullmatch("path with spaces")
    assert rx.fullmatch("app/path with spaces/x.py")
    (rule,) = facts._rules("path\\ with\\ spaces @kestrel-co/docs\n")  # pyright: ignore[reportPrivateUsage]
    assert rule[1] == ["kestrel-co/docs"]
    assert rule[0].fullmatch("path with spaces")


def test_codeowners_inner_doublestar_matches_zero_or_more_dirs() -> None:
    rx = facts._glob("a/**/b")  # pyright: ignore[reportPrivateUsage]
    assert rx.fullmatch("a/b")
    assert rx.fullmatch("a/x/y/b")
    assert rx.fullmatch("a/b/c.py")
    assert not rx.fullmatch("a/xb")


def test_codeowners_negation_line_is_ignored() -> None:
    """CODEOWNERS has no ``!``: the line is skipped, so the rule above it still owns."""
    rules = facts._rules("* @kestrel-co/everyone\n!app/util.py @lead-z\n")  # pyright: ignore[reportPrivateUsage]
    assert len(rules) == 1
    assert facts._owners(rules, "app/util.py") == ["kestrel-co/everyone"]  # pyright: ignore[reportPrivateUsage]
