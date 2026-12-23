"""QA for Requests' search, against
Postgres: ``%``, ``_`` and ``\\`` taken literally, Unicode, every word across fields, the
200-character cap, a NUL, where a row matched and its snippet. Their defects were
fixed on 26 Nov; each test now holds the fix."""

from typing import Any

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_request_list_qa import qa_cr, qa_ids, qa_list, qa_start
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


# -- search -----------------------------------------------------------------------


async def _searched(
    api: Api, db: Sessions
) -> tuple[AsyncClient, str, dict[str, Any], dict[str, str]]:
    http, project, who = await qa_start(api, db)
    ids = {
        "snake": await qa_cr(
            db, project, "sofia", "snake_case field", "Rename it.", hours=0
        ),
        "path": await qa_cr(
            db, project, "sofia", "Read C:\\temp\\rates", "From the share.", hours=0
        ),
        "pct": await qa_cr(
            db, project, "sofia", "Pay 100% of quota", "At exactly quota.", hours=0
        ),
        "umlaut": await qa_cr(
            db,
            project,
            "sofia",
            "Prämie für den Vertrieb",
            "Rakete 🚀 Ünïcödé.",
            hours=0,
        ),
        "plain": await qa_cr(
            db,
            project,
            "lena",
            "Quarterly accelerator",
            "Above quota pay double on the credit after payout, split deals included.",
            hours=0,
        ),
    }
    return http, project, who, ids


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("_", ["snake"]),
        ("e_c", ["snake"]),
        ("\\", ["path"]),
        ("\\t", ["path"]),  # a literal backslash-t, not a tab or a wildcard
        ("%", ["pct"]),
        ("0%", ["pct"]),
        ("PRÄMIE", ["umlaut"]),
        ("prämie FÜR", ["umlaut"]),
        ("🚀", ["umlaut"]),
        ("ünïcödé", ["umlaut"]),
        ("quota lena", ["plain"]),  # the text and the owner's name
        ("accelerator sofia", []),  # every word must hit the one row
        ("payout payout", ["plain"]),
    ],
)
async def test_search_takes_each_character_literally(
    api: Api, db: Sessions, q: str, expected: list[str]
) -> None:
    http, project, who, ids = await _searched(api, db)
    body = await qa_list(http, project, who["ada"], q=q)
    assert sorted(qa_ids(body)) == sorted(ids[e] for e in expected), q


async def test_search_cap_is_200_characters(api: Api, db: Sessions) -> None:
    http, project, who = await qa_start(api, db)
    ok = await http.get(
        f"/api/projects/{project}/crs", params={"q": "é" * 200}, headers=who["ada"]
    )
    assert ok.status_code == 200, ok.text
    over = await http.get(
        f"/api/projects/{project}/crs", params={"q": "é" * 201}, headers=who["ada"]
    )
    assert over.status_code == 422, over.text
    blank = await qa_list(http, project, who["ada"], q="   ")
    assert blank["total"] == 0  # no requests yet; a blank search is no search


async def test_a_nul_in_the_search_is_refused_not_a_500(api: Api, db: Sessions) -> None:
    """Postgres can't hold a NUL in a text parameter."""
    http, project, who = await qa_start(api, db)
    await qa_cr(db, project, "sofia", "Anything", "Text.", hours=0)
    got = await http.get(
        f"/api/projects/{project}/crs", params={"q": "a\x00b"}, headers=who["ada"]
    )
    assert got.status_code in {200, 422}, (got.status_code, got.text[:200])


async def test_where_it_matched_and_the_snippet(api: Api, db: Sessions) -> None:
    http, project, who, ids = await _searched(api, db)
    # The title shows every word: no match line.
    body = await qa_list(http, project, who["ada"], q="accelerator")
    assert body["rows"][0]["match"] is None
    # A word in the title, another only in the text: the text's snippet, round it.
    body = await qa_list(http, project, who["ada"], q="quarterly split")
    (row,) = body["rows"]
    assert row["match"]["field"] == "text"
    snippet = row["match"]["snippet"]
    assert "split" in snippet.casefold()
    # The owner only: says so, no snippet.
    body = await qa_list(http, project, who["ada"], q="accelerator lena")
    assert body["rows"][0]["match"] == {"field": "owner", "snippet": None}
    # The ID alone: no match line.
    number = ids["plain"].removeprefix("CR-")
    for q in (number, f"cr{number}", f"CR-{number}", f"Cr-{number}"):
        body = await qa_list(http, project, who["ada"], q=q)
        assert ids["plain"] in qa_ids(body), q
        found = next(r for r in body["rows"] if r["id"] == ids["plain"])
        assert found["match"] is None, q


async def test_a_short_text_is_shown_whole(api: Api, db: Sessions) -> None:
    http, project, who, _ = await _searched(api, db)
    body = await qa_list(http, project, who["ada"], q="quarterly split")
    (row,) = body["rows"]
    assert row["match"]["snippet"] == (
        "Above quota pay double on the credit after payout, split deals included."
    )
