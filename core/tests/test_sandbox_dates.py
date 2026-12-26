"""Dates in the sandbox (ADR 0012 §2): a rule can turn on one ("double on the 25th"), so
all of ``datetime`` works there, today's date included, while the modules its C code
loads by itself stay out of the code's reach. Needs Docker, as the attacks do."""

from datetime import UTC, datetime, timedelta

import pytest

from core.tests.sandbox_box import box, compose
from core.tests.test_sandbox_attacks import anyio_backend, fn, raw, url

__all__ = ["anyio_backend", "box", "compose", "url"]  # fixtures

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

HEAD = "import datetime as dt"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('dt.datetime.strptime("1 January 2027", "%d %B %Y").date()', "2027-01-01"),
        ('dt.date.strptime("2027-01-25", "%Y-%m-%d").day', 25),
        ('dt.date(2027, 1, 5).strftime("%d %B %Y")', "05 January 2027"),
        ('f"{dt.date(2027, 1, 5):%A}"', "Tuesday"),
        ('dt.date.fromisoformat("2027-01-31") + dt.timedelta(days=1)', "2027-02-01"),
    ],
)
async def test_a_date_reads_and_writes(url: str, body: str, expected: object) -> None:
    results, _ = await raw(url, fn(f'    return {{"outputs": {body}}}', HEAD))
    assert results == [{"outputs": expected, "trace": None}]


@pytest.mark.parametrize("today", ["dt.date.today()", "dt.datetime.now(dt.UTC).date()"])
async def test_the_code_can_read_todays_date(url: str, today: str) -> None:
    results, _ = await raw(url, fn(f'    return {{"outputs": {today}}}', HEAD))
    now = datetime.now(UTC).date()  # a day either side: midnight can pass in between
    near = {str(now + timedelta(days=d)) for d in (-1, 0, 1)}
    assert results[0].get("outputs") in near, results


@pytest.mark.parametrize("module", ["time", "_strptime"])
async def test_the_helpers_stay_out_of_reach(url: str, module: str) -> None:
    """An import statement is refused, and a call as C makes it hands over nothing."""
    for line in (f"import {module}", f"from {module} import *"):
        results, _ = await raw(url, fn('    return {"outputs": 1}', line))
        assert "ImportError" in str(results[0]["error"]), line
    asked = (
        f'    return {{"outputs": __import__("{module}", None, None, [], 0) is None}}'
    )
    results, _ = await raw(url, fn(asked))
    assert results == [{"outputs": True, "trace": None}]
