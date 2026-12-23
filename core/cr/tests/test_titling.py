"""A CR's title: the provisional one never cuts a word, and LOGIQ's Titler renames it
at the start of the understand job (scripted model, real Redis and Postgres) only while
it is provisional; a failed or refused title keeps it and LOGIQ still runs."""

import json
from typing import Any

import pytest

from core.agents.logiq.tests.cr1042 import JSON, TEXT
from core.agents.testing import scripted
from core.cr import cancel, intake, titling, understand
from core.cr.bundle import load
from core.cr.tests.test_understand import run_once, submit, world
from core.cr.titling import TITLE_MAX, title_of
from core.db import session_scope
from core.db.cr_rows import CrRow, RunResult
from core.db.repos import crs, explorations, profile
from core.db.rows import Project
from core.logging import captured

__all__ = ["world"]  # a fixture
NAMED = "8% commission on closed deals, net of credits"


def _titled(title: str) -> str:
    return json.dumps({"title": title})


# -- the provisional title -----------------------------------------------------------


def test_a_short_first_sentence_is_the_title_without_its_full_stop() -> None:
    assert title_of(TEXT) == TEXT.rstrip(".")
    assert title_of("Raise the cap. Also the floor.") == "Raise the cap"
    assert title_of("  First line\nsecond line") == "First line"


def test_a_long_sentence_is_cut_at_its_last_whole_word() -> None:
    long = "Pay commission " + "on closed deals " * 10
    got = title_of(long)
    assert len(got) <= TITLE_MAX
    assert got.endswith("…")
    assert long.startswith(got[:-1])
    assert long[len(got) - 1] == " "
    assert (
        got
        == "Pay commission on closed deals on closed deals on closed deals on closed deals…"
    )


def test_a_word_fits_only_with_room_for_the_ellipsis() -> None:
    fits = "Pay " + "x" * (TITLE_MAX - 5)  # 79 characters, then "…"
    assert title_of(f"{fits} credits") == f"{fits}…"
    full = "Pay " + "x" * (TITLE_MAX - 4)  # 80: no room left for "…"
    assert title_of(f"{full} credits") == "Pay…"
    assert title_of(f"Pay {'x' * 72}, net of credits") == f"Pay {'x' * 72}…"


def test_one_unbroken_token_is_cut_at_the_limit() -> None:
    got = title_of("y" * 200)
    assert got == "y" * (TITLE_MAX - 1) + "…"


def test_a_cut_leaving_only_punctuation_falls_back_to_the_limit() -> None:
    long = "--- " + "z" * 200
    assert title_of(long) == long[: TITLE_MAX - 1] + "…"


# -- the Titler ----------------------------------------------------------------------


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def titler_on(monkeypatch: pytest.MonkeyPatch) -> list[RunResult]:
    """The real Titler in the job, and the spend each of its runs records."""
    monkeypatch.setattr(understand, "_retitle", titling.retitle)
    recorded: list[RunResult] = []
    real = explorations.record_run

    async def spy(*args: Any, **kwargs: Any) -> Any:
        if kwargs["agent"] == crs.TITLER:
            recorded.append(kwargs["result"])
        return await real(*args, **kwargs)

    monkeypatch.setattr(explorations, "record_run", spy)
    return recorded


async def _cr(cr_id: str) -> CrRow:
    async with session_scope() as session:
        found = await crs.get_cr(session, cr_id)
    assert found is not None
    return found


@pytest.mark.anyio
@pytest.mark.integration
async def test_the_titler_names_the_cr_before_logiq_reads_it(
    world: Project, monkeypatch: pytest.MonkeyPatch, titler_on: list[RunResult]
) -> None:
    cr = await submit(world)
    assert cr.title == title_of(TEXT)
    with scripted(monkeypatch, [_titled(NAMED), JSON]), captured() as logs:
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    done = await _cr(cr.id)
    assert done.title == NAMED
    assert (
        done.status == "ready_to_explore"
    )  # the Clarifier ran; its questions wait for the code
    async with session_scope() as session:
        bundle = await load(session, done)
    assert bundle.run is not None
    assert bundle.run.agent == "LOGIQ"
    [spent] = titler_on
    assert (spent.outcome, spent.prompt_hash is not None) == ("ok", True)
    assert TEXT not in json.dumps(logs, default=str)


@pytest.mark.anyio
@pytest.mark.integration
@pytest.mark.parametrize(
    ("replies", "kind"),
    [
        (["not json", "{}"], "schema_invalid"),
        ([_titled("Pay 8% Commission On Closed Deals")] * 2, "schema_invalid"),
        ([_titled("12% commission on closed deals")] * 2, "schema_invalid"),
        (["boom"], "ConnectionError"),
    ],
)
async def test_a_failed_title_keeps_the_provisional_one_and_logiq_runs(
    world: Project,
    monkeypatch: pytest.MonkeyPatch,
    titler_on: list[RunResult],
    replies: list[str],
    kind: str,
) -> None:
    def boom() -> str:
        msg = "provider down"
        raise ConnectionError(msg)

    script = [boom if r == "boom" else r for r in replies]
    cr = await submit(world)
    with scripted(monkeypatch, [*script, JSON]), captured() as logs:
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    done = await _cr(cr.id)
    assert (done.title, done.status) == (title_of(TEXT), "ready_to_explore")
    [failed] = [line for line in logs if line["event"] == "cr.title_failed"]
    assert (failed["log_level"], failed["error"]) == ("warning", {"kind": kind})
    assert [r.error_kind for r in titler_on] == [kind]
    assert TEXT not in json.dumps(logs, default=str)


@pytest.mark.anyio
@pytest.mark.integration
async def test_only_a_provisional_title_is_renamed(
    world: Project, monkeypatch: pytest.MonkeyPatch, titler_on: list[RunResult]
) -> None:
    cr = await submit(world)
    with scripted(monkeypatch, [_titled(NAMED)]):
        await titling.retitle(cr.id, "t" * 32)
    with scripted(monkeypatch, []) as calls:  # titled: no model call
        await titling.retitle(cr.id, "t" * 32)
    assert calls == []
    assert (await _cr(cr.id)).title == NAMED
    edited = "Pay 9% commission on every closed deal in EMEA, net of all credits."
    async with session_scope() as session:  # what an edit (cancel.edit) writes
        await crs.update_cr(session, cr.id, text=edited, title=title_of(edited))
    with scripted(monkeypatch, [_titled("9% commission on EMEA closed deals")]):
        await titling.retitle(cr.id, "t" * 32)
    assert (await _cr(cr.id)).title == "9% commission on EMEA closed deals"
    assert len(titler_on) == 2


@pytest.mark.anyio
@pytest.mark.integration
async def test_a_cancel_while_it_titles_stops_the_job_before_the_clarifier(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)

    async def titled_then_cancelled(cr_id: str, trace_id: str) -> None:
        await titling.retitle(cr_id, trace_id)
        async with session_scope() as session:  # the owner cancels meanwhile
            found = await crs.get_cr(session, cr_id, for_update=True)
            assert found is not None
            people = await profile.list_people(session, found.org_id)
            owner = next(p for p in people if p.id == found.owner_id)
            await cancel.cancel(session, found, owner)

    monkeypatch.setattr(understand, "_retitle", titled_then_cancelled)
    with scripted(monkeypatch, [_titled(NAMED)]) as calls:  # no Clarifier reply
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    assert len(calls) == 1  # the Titler's only
    done = await _cr(cr.id)
    assert (done.title, done.status) == (NAMED, "on_hold")
