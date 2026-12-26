"""Check 1 on dates: people write "1 January 2027" and records hold ``2027-01-01``. Code
can tell they are the same day, so a param may hold either."""

import pytest

from core.agents.protolab.checks import param_problems
from core.agents.protolab.figures import Sources, dates_in
from core.agents.protolab.schemas import FromCite, FromDecision, FromRequest, Param

REQUEST = "From 1 January 2027, stop capping commission at quota."


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("From 1 January 2027, stop", {"2027-01-01"}),
        ("from the 25th of December, 2026", {"2026-12-25"}),
        ("starting Sept. 3rd, 2026", {"2026-09-03"}),
        ("between Jan 31 2027 and 1 May 2027", {"2027-01-31", "2027-05-01"}),
        ("in January 2027", set[str]()),  # no day
        ("on 31 February 2027", set[str]()),  # no such day
        ("on 01/02/2027", set[str]()),  # two days, by country
        ("mark 5 marches 2027", set[str]()),
    ],
)
def test_a_day_is_read_only_when_its_month_is_in_words(
    text: str, days: set[str]
) -> None:
    assert dates_in(text) == days


@pytest.mark.parametrize("value", ["1 January 2027", "2027-01-01"])
def test_a_date_param_holds_the_requests_day_either_way(value: str) -> None:
    source = FromRequest(request="From 1 January 2027")
    param = Param(name="effective_date", value=value, source=source)
    assert param_problems(param, Sources(request=REQUEST)) == []


def test_another_day_is_refused() -> None:
    source = FromRequest(request="From 1 January 2027")
    param = Param(name="effective_date", value="2027-01-02", source=source)
    assert param_problems(param, Sources(request=REQUEST)) == [
        "param effective_date: '2027-01-02' isn't in its request quote"
    ]


def test_a_decisions_date_reads_the_same_and_a_cited_line_stays_exact() -> None:
    sources = Sources(request=REQUEST, decisions={"D1": "Deals from 1 May 2027"})
    decided = Param(
        name="starts", value="2027-05-01", source=FromDecision(decision="D1")
    )
    assert param_problems(decided, sources) == []
    cited = Param(
        name="starts", value="2027-05-01", source=FromCite(cite="r", lines=[1])
    )
    assert param_problems(cited, sources, {"r": "# since 1 May 2027"}) == [
        "param starts: '2027-05-01' isn't in r lines [1]"
    ]
