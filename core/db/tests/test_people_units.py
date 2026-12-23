"""ADR 0014's pure parts, with no database: the server-made project slug, a business
user's login, and the name a person created from that login is shown by."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.db.repos.logins import as_login, display_name_for
from core.db.repos.profile import next_slug, slug_for


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Sales Comp 2027", "sales-comp-2027"),
        ("Ünïcode ✓", "unicode"),
        ("  --S&OP / FY27--  ", "s-op-fy27"),
        ("✓✓", "project"),
        ("", "project"),
    ],
)
def test_the_slug_comes_from_the_name(name: str, slug: str) -> None:
    assert slug_for(name) == slug


@given(st.text(max_size=300))
def test_every_slug_is_short_lowercase_ascii_with_single_hyphens(name: str) -> None:
    slug = slug_for(name)
    assert slug
    assert len(slug) <= 56
    assert slug == slug.strip("-")
    assert "--" not in slug
    assert all(c.isascii() and (c.isdigit() or c.islower() or c == "-") for c in slug)


def test_a_clash_takes_the_next_number() -> None:
    assert next_slug("comp", set()) == "comp"
    assert next_slug("comp", {"comp"}) == "comp-2"
    assert next_slug("comp", {"comp", "comp-2", "comp-4"}) == "comp-3"


def test_an_email_login_is_lowercased_and_a_username_keeps_its_case() -> None:
    assert as_login("  Priya@Acme.TEST ") == "priya@acme.test"
    assert as_login(" Priya ") == "Priya"


def _alnum(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


@pytest.mark.parametrize(
    ("login", "name"),
    [
        ("maria.lopez@example.com", "Maria Lopez"),
        ("arjun.k@example.com", "Arjun K"),
        ("mary-jane.o_brien@example.com", "Mary-Jane O Brien"),
        ("josé.garcía@example.test", "José García"),
        ("ana.de.la.cruz@example.test", "Ana De La Cruz"),
        ("McDonald.Jane@example.test", "McDonald Jane"),
        ("jordan2.r@example.test", "Jordan2 R"),
    ],
)
def test_an_email_login_becomes_the_name_in_its_local_part(
    login: str, name: str
) -> None:
    assert display_name_for(login) == name


@pytest.mark.parametrize("login", ["admin", "comp", "finance", "Priya", "a.b"])
def test_a_login_that_is_not_an_email_is_its_own_name(login: str) -> None:
    assert display_name_for(login) == login


@pytest.mark.parametrize(
    ("login", "name"),
    [
        ("hr@example.com", "hr"),
        ("admin@example.com", "admin"),
        ("jordan2@example.com", "jordan2"),
        ("it-support@example.com", "it-support"),
        ("mcdonald@example.com", "mcdonald"),
        ("priya+test@example.com", "priya+test"),
        ("2026.07@example.com", "2026.07"),
        ("@example.com", "@example.com"),
    ],
)
def test_a_name_we_would_have_to_guess_is_left_as_it_was_typed(
    login: str, name: str
) -> None:
    assert display_name_for(login) == name


@given(st.text(max_size=120))
def test_a_derived_name_holds_the_local_part_and_nothing_else(handle: str) -> None:
    """Whatever the login, the name shown is the local part's letters and digits, in
    order: nothing invented, and never the address itself."""
    login = as_login(handle)
    name = display_name_for(login)
    basis = login if "@" not in login else (login.partition("@")[0] or login)
    assert _alnum(name) == _alnum(basis)
    assert "@" not in name or name == login
