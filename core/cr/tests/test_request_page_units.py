"""Requests' list page, pure: the
sorts (and the old created-at order they replace), the Needs you toggle and its count,
Waiting on and Raised by with their facets, paging and totals; the search's words,
where a row matched and its snippet."""

import uuid
from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.cr.list_schemas import CrSummary, TabCounts
from core.cr.request_lists import Filters, Listed, ordered, page
from core.cr.request_search import AFTER, BEFORE, match, snippet, words
from core.cr.schema_base import PersonRef
from core.cr.schemas import RiskBadge, WaitsOn
from core.cr.stage_base import YOU, button, make
from core.cr.tests.fixture import AT, CR

SOFIA = PersonRef(id=uuid.uuid4(), display_name="Sofia")
OMAR = PersonRef(id=uuid.uuid4(), display_name="Omar")
FINANCE = WaitsOn(kind="department", id=uuid.uuid4(), name="Finance")
AISHA = WaitsOn(kind="person", id=uuid.uuid4(), name="Aisha")
AGENT = WaitsOn(kind="agent", id=None, name="PROTOLAB")
COUNTS = TabCounts(mine=1, involved=2, completed=3, archived=4)


def row(
    n: int,
    *,
    updated: int,
    created: int = 0,
    risk: int | None = None,
    needs: bool = False,
    waits: tuple[WaitsOn, ...] = (),
) -> CrSummary:
    """CR-<n>, updated and raised that many hours after ``AT``."""
    action = button("Approve the behaviour", primary=True) if needs else None
    state = "action" if needs else "running" if AGENT in waits else "waiting"
    stage = make(
        "approve",
        state,
        "words",
        since=AT + timedelta(hours=updated),
        action=action,
        agent="PROTOLAB" if AGENT in waits else None,
        waits=waits,
    )
    badge = RiskBadge(level=risk, label="Low", phase="final") if risk else None
    return CrSummary(
        id=f"CR-{n}",
        title=f"Request {n}",
        status="in_business_review",
        status_at=AT,
        created_at=AT + timedelta(hours=created),
        updated_at=AT + timedelta(hours=updated),
        risk=badge,
        stage=stage,
        needs_you=needs,
        external=None,
    )


def listed(*rows: CrSummary, owner: PersonRef = SOFIA) -> list[Listed]:
    return [Listed(row=r, owner=owner) for r in rows]


def ids(rows: list[CrSummary]) -> list[str]:
    return [r.id for r in rows]


# -- the sort ---------------------------------------------------------------------

# Raised 1044, 1045, 1046 in that order, but 1044 moved last: the old order (raised,
# newest first) put 1046 first while 1044's row showed the newest time.
ROWS = [
    row(1044, created=1, updated=9, risk=2),
    row(1045, created=2, updated=3, risk=4),
    row(1046, created=3, updated=5),
]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("updated", ["CR-1044", "CR-1046", "CR-1045"]),
        ("updated_asc", ["CR-1045", "CR-1046", "CR-1044"]),
        ("created", ["CR-1046", "CR-1045", "CR-1044"]),
        ("risk", ["CR-1045", "CR-1044", "CR-1046"]),
    ],
)
def test_each_sort_orders_the_whole_list(sort: str, expected: list[str]) -> None:
    assert ids(ordered(ROWS, sort)) == expected  # pyright: ignore[reportArgumentType]


def test_updated_is_the_rows_own_time_not_when_it_was_raised() -> None:
    """The 26 Nov bug: ``list_crs`` ordered by ``created_at`` while the row showed the
    stage's time, so a request that just moved sat below older ones."""
    by_raised = sorted(ROWS, key=lambda r: r.created_at, reverse=True)
    assert ids(by_raised) != ids(ordered(ROWS, "updated"))
    shown = [r.updated_at for r in ordered(ROWS, "updated")]
    assert shown == sorted(shown, reverse=True)


@pytest.mark.parametrize("sort", ["updated", "updated_asc", "created", "risk"])
def test_ties_go_by_id_newest_first(sort: str) -> None:
    tied = [row(n, updated=1, risk=3) for n in (1050, 1100, 1099)]
    assert ids(ordered(tied, sort)) == ["CR-1100", "CR-1099", "CR-1050"]  # pyright: ignore[reportArgumentType]


def test_risk_ties_go_by_update_and_no_risk_is_last() -> None:
    rows = [
        row(1001, updated=1, risk=3),
        row(1002, updated=2),
        row(1003, updated=0, risk=3),
    ]
    assert ids(ordered(rows, "risk")) == ["CR-1001", "CR-1003", "CR-1002"]


# -- the filters, counts and facets ------------------------------------------------

MIXED = [
    *listed(
        row(1001, updated=1, needs=True),
        row(1002, updated=2, waits=(FINANCE,)),
        row(1003, updated=3, waits=(AGENT,)),
    ),
    *listed(
        row(1004, updated=4, waits=(FINANCE, AISHA)),
        row(1005, updated=5, needs=True),
        owner=OMAR,
    ),
]


def test_no_filter_is_the_whole_tab_with_its_counts() -> None:
    out = page(MIXED, COUNTS, Filters())
    assert ids(out.rows) == ["CR-1005", "CR-1004", "CR-1003", "CR-1002", "CR-1001"]
    assert (out.total, out.needs_you, out.counts) == (5, 2, COUNTS)
    waiting = [(f.id, f.label, f.count) for f in out.facets.waiting]
    assert waiting == [
        ("agent", "An agent working", 1),
        (f"person:{AISHA.id}", "Aisha", 1),
        (f"department:{FINANCE.id}", "Finance", 2),
    ]  # no "you": the toggle is that
    assert [(f.id, f.name, f.count) for f in out.facets.raised_by] == [
        (OMAR.id, "Omar", 2),
        (SOFIA.id, "Sofia", 3),
    ]


def test_the_needs_you_toggle_and_its_count() -> None:
    out = page(MIXED, COUNTS, Filters(needs_you=True))
    assert (ids(out.rows), out.total, out.needs_you) == (["CR-1005", "CR-1001"], 2, 2)
    assert out.facets.waiting == []  # nothing that needs you waits on anyone else
    waiting = page(MIXED, COUNTS, Filters(waiting=f"department:{FINANCE.id}"))
    assert waiting.needs_you == 2  # Waiting on doesn't move the toggle's count


def test_waiting_on_a_department_a_person_or_an_agent() -> None:
    finance = page(MIXED, COUNTS, Filters(waiting=f"department:{FINANCE.id}"))
    assert (ids(finance.rows), finance.total) == (["CR-1004", "CR-1002"], 2)
    assert len(finance.facets.waiting) == 3  # its own options stay, counted
    assert [(f.name, f.count) for f in finance.facets.raised_by] == [
        ("Omar", 1),
        ("Sofia", 1),
    ]
    person = page(MIXED, COUNTS, Filters(waiting=f"person:{AISHA.id}"))
    assert ids(person.rows) == ["CR-1004"]
    assert ids(page(MIXED, COUNTS, Filters(waiting="agent")).rows) == ["CR-1003"]


def test_raised_by_and_its_facet() -> None:
    out = page(MIXED, COUNTS, Filters(raised_by=OMAR.id))
    assert (ids(out.rows), out.total) == (["CR-1005", "CR-1004"], 2)
    assert len(out.facets.raised_by) == 2  # its own facet ignores it
    assert [(f.label, f.count) for f in out.facets.waiting] == [
        ("Aisha", 1),
        ("Finance", 1),
    ]
    both = page(MIXED, COUNTS, Filters(raised_by=OMAR.id, needs_you=True))
    assert ids(both.rows) == ["CR-1005"]


def test_paging_cuts_the_sorted_list_and_totals_count_it_all() -> None:
    first = page(MIXED, COUNTS, Filters(limit=2))
    assert (ids(first.rows), first.total) == (["CR-1005", "CR-1004"], 5)
    last = page(MIXED, COUNTS, Filters(limit=2, offset=4))
    assert (ids(last.rows), last.total) == (["CR-1001"], 5)
    past = page(MIXED, COUNTS, Filters(offset=9))
    assert (past.rows, past.total, past.needs_you) == ([], 5, 2)


def test_you_is_never_a_waiting_option() -> None:
    mine = listed(row(1001, updated=1, waits=(YOU,)))
    assert page(mine, COUNTS, Filters()).facets.waiting == []


# -- the search ---------------------------------------------------------------------


def test_words_are_each_once_as_typed() -> None:
    assert words("  net  credits net ") == ["net", "credits"]
    assert words(None) == words("") == []


KEYED = CR.model_copy(
    update={
        "external_system": "acme",
        "external_key": "REQ-12",
        "external_url": "https://example.test/browse/REQ-12",
    }
)


@pytest.mark.parametrize(
    ("q", "field"),
    [
        ("commission", None),  # the title shows it
        ("1042", None),  # the ID shows it
        ("cr-1042", None),
        ("CR1042", None),
        ("customer", "text"),
        ("8% customer", "text"),
        ("req-12", "external_key"),
        ("sofia", "owner"),
        ("Pay sofia", "owner"),
    ],
)
def test_match_says_where_a_hit_the_title_hides_is(q: str, field: str | None) -> None:
    found = match(KEYED, "Sofia", words(q))
    assert (found.field if found else None) == field
    if found and found.field == "text":
        assert found.snippet is not None
        assert "customer" in found.snippet
    elif found:
        assert found.snippet is None


def test_no_search_is_no_match() -> None:
    assert match(KEYED, "Sofia", []) is None


TEXT = (
    "Starting next quarter, pay sales reps an 8% commission on every closed deal, "
    "calculated on the deal amount net of any customer credits issued before the "
    "payout date, and flag credits posted after payout as a variance."
)


def test_a_snippet_is_cut_on_words_round_the_first_hit() -> None:
    cut = snippet(TEXT, "Customer")
    assert cut.startswith("…")
    assert cut.endswith("…")
    inner = cut.strip("…")
    assert "customer credits" in inner
    assert inner in TEXT
    assert TEXT[TEXT.index(inner) - 1] == " "  # began on a word
    assert TEXT[TEXT.index(inner) + len(inner)] == " "  # ended on one
    assert len(cut) <= BEFORE + AFTER + len("customer") + 2
    assert snippet("Short request", "short") == "Short request"
    short = "Above quota pay double on the credit after payout, split deals included."
    assert snippet(short, "split") == short  # the window shifts: a short text is whole
    assert snippet("Pay\n\n  8%  now", "8%") == "Pay 8% now"


@given(
    st.lists(st.text(alphabet="abcdef%_ ", min_size=1, max_size=12), min_size=1),
    st.integers(min_value=0),
)
def test_a_snippet_always_holds_its_hit(parts: list[str], pick: int) -> None:
    text = " ".join(parts)
    present = [w for w in text.split() if w]
    if not present:
        return
    word = present[pick % len(present)]
    cut = snippet(text, word)
    assert word.casefold() in cut.casefold()
    assert cut.strip("…") in " ".join(text.split())
    assert len(cut) <= BEFORE + AFTER + len(word) + 2
