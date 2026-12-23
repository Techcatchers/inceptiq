"""The explore stage end to end (ADR 0007), on the scratch Postgres and the test Redis with
a fake sync and a scripted model: the four moves, a blocking code question and its
answer with one model call in total, the states of an unreadable repo, the failure
paths, the author question, and that no source text is stored or served."""

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from core import queue
from core.agents.testing import scripted
from core.cr import answers, explore, explore_map, impact_view, snapshot, tabs, views
from core.cr.answers import Refused
from core.cr.bundle import Bundle, load
from core.cr.explore_read import UNREADABLE
from core.cr.schemas import AnswerIn
from core.cr.tests.explore_world import (
    NET,
    NO_LINK,
    World,
    code_question,
    connect,
    make_world,
    new_cr,
    note_reply,
)
from core.db import session_scope
from core.db.repos import crs, explorations, graph, profile
from core.db.rows import Person
from core.db.testing import grant
from core.tests.conftest import remote

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["remote"]  # the synthetic repo fixture
REVIEW = ["exploring", "impact_mapped", "risk_assessed", "in_business_review"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def world(
    engine_on: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    yield await make_world(tmp_path, monkeypatch)
    await queue.disconnect()


async def bundle_of(cr_id: str) -> Bundle:
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        return await load(session, cr)


def moves(bundle: Bundle) -> list[str]:
    return [e.to_status or "" for e in bundle.events if e.type == "status_changed"]


async def person(world: World, login: str) -> Person:
    async with session_scope() as session:
        found = await profile.list_people(session, world.org_id)
    return next(p for p in found if p.login == login)


async def test_it_maps_reads_scores_and_rests_in_business_review(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply()]) as calls:
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert moves(bundle) == REVIEW
    assert world.syncs == ["acme/billing"]
    row = bundle.explorations[0]
    assert (row.outcome, row.agent_run_id is not None) == ("ok", True)
    assert "source" not in json.dumps(row.impact).replace('"source": null', "")
    assert row.notes is not None
    assert list(snapshot.notes(row)) == [NET]
    # the Explorer's slices are delimited data with file line numbers
    linker, sent = (c["messages"][-1]["content"] for c in calls)
    assert '<map repo="acme/billing"' in str(linker)  # step 2b, before the read
    assert "def net_of_credits" not in str(linker)  # the map holds no body
    assert f'<slice ref="{NET}"' in str(sent)
    assert "9: def net_of_credits(amount, credits):" in str(sent)
    async with session_scope() as session:
        assert cr_id not in await crs.unfinished_runs(session)
    explored = next(e for e in bundle.events if e.type == "explored")
    assert explored.data["slices_read"] == 3  # the three functions code chose
    # the author question: one, non-blocking, for a dev lead, with no consequence
    author = next(q for q in bundle.questions if q.key.startswith("code.author"))
    named = bundle.departments[author.department_id] if author.department_id else None
    assert (author.blocking, named and named.name, author.status) == (
        False,
        "Engineering",
        "asked",
    )
    assert bundle.risk is not None
    # no CODEOWNERS and an unknown author: nobody owns it yet, so unmeasured
    assert set(bundle.risk.unmeasured) == {"money", "people", "coordination"}
    assert (bundle.risk.level, bundle.risk.impact * bundle.risk.likelihood) == (
        "High",
        15,
    )
    out = impact_view.impact(bundle)
    assert (out.state, out.reading, out.stale, out.unavailable) == (
        "done",
        "done",
        False,
        None,
    )
    assert [s.state for s in out.systems] == ["done"]
    rates = next(f for f in out.files if f.path == "app/commission/rates.py")
    assert rates.in_impact_set
    assert (rates.churn_365d, rates.owners[0].status) == (14, "unknown")
    noted = next(s for s in rates.symbols if s.ref == NET)
    assert noted.note is not None
    assert (noted.note.lines, noted.call_sites) == ([9, 12], 7)
    assert "def net_of_credits" not in out.model_dump_json()
    header = views.cr_out(bundle, world.people["sofia"])
    assert (header.run.stage, header.run.state) == ("explore", "idle")
    assert header.unavailable.impact is None


async def test_again_at_the_same_commit_reuses_the_reading(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply()]) as calls:
        await explore.explore(cr_id=cr_id)
        await explore.explore(cr_id=cr_id)  # from business review: no transition
    assert len(calls) == 2  # the Linker and the Explorer, each once: both reused
    bundle = await bundle_of(cr_id)
    assert moves(bundle) == REVIEW
    latest, first = bundle.explorations[0], bundle.explorations[1]
    assert (latest.agent_run_id, latest.notes) == (None, first.notes)
    assert impact_view.impact(bundle).reading == "done"
    assert sum(q.key.startswith("code.author") for q in bundle.questions) == 1


async def test_a_blocking_code_question_waits_and_its_answer_explores_again(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(
        monkeypatch,
        [NO_LINK, note_reply(code_question(blocking=True)), note_reply()],
    ) as calls:
        await explore.explore(cr_id=cr_id)
        bundle = await bundle_of(cr_id)
        assert moves(bundle) == ["exploring", "needs_clarification", "awaiting_answers"]
        asked = next(
            q for q in bundle.questions if q.key == "finance.credits.per_invoice"
        )
        assert asked.given_against["code"] == {
            "ref": NET,
            "lines": [11, 12],
            "commit": "a" * 40,
        }
        tomas = await person(world, "tomas")
        async with session_scope() as session:
            out = await answers.answer(
                session, tomas, asked.id, AnswerIn(option_id="per_invoice")
            )
        assert out.code is not None
        assert (out.code.path, out.code.lines) == ("app/commission/rates.py", [11, 12])
        assert (await bundle_of(cr_id)).cr.status == "ready_to_explore"
        await explore.explore(cr_id=cr_id)
    # LOGIQ 0.12.0: the Linker's link is kept (same words, same commit), but the answer
    # is read with the code again, in case it opens another choice there
    assert len(calls) == 3
    assert moves(await bundle_of(cr_id))[-4:] == REVIEW


async def test_no_code_connection_goes_on_unmapped(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(world)
    with scripted(
        monkeypatch,
        [
            NO_LINK,
        ],
    ):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert moves(bundle) == REVIEW
    assert any(e.reason == explore.NO_CODE for e in bundle.events)
    out = impact_view.impact(bundle)
    assert (out.unavailable, out.systems, out.reading) == (
        "no_code_connection",
        [],
        "not_run",
    )
    assert bundle.risk is not None
    assert bundle.risk.level == "High"  # unmeasured, not failed: no raise


async def test_a_sync_that_never_ends_fails_at_the_limit_and_raises_one_step(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    world.finish_syncs = False
    monkeypatch.setattr(explore_map, "WAIT_S", 10)  # 5 polls on the fake clock, at once
    cr_id = await new_cr(world)
    with scripted(
        monkeypatch,
        [
            NO_LINK,
        ],
    ):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert moves(bundle) == REVIEW
    out = impact_view.impact(bundle)
    assert [(s.state, s.error) for s in out.systems] == [
        ("failed", "the sync didn't finish in time")
    ]
    assert out.unavailable == "read_failed"
    assert bundle.risk is not None
    assert bundle.risk.level == "Very High"  # High, raised one step
    assert impact_view.can_explore_again(bundle)


async def test_a_connection_needing_a_reconnect_is_blocked_and_not_synced(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0], health="needs_reconnect")
    cr_id = await new_cr(world)
    with scripted(
        monkeypatch,
        [
            NO_LINK,
        ],
    ):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert world.syncs == []
    out = impact_view.impact(bundle)
    assert [s.state for s in out.systems] == ["blocked_on_access"]
    assert any(
        e.type == "finding" and "needs a reconnect" in (e.reason or "")
        for e in bundle.events
    )


async def test_a_provider_error_fails_the_run_keeps_the_snapshot_and_retry_works(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)

    def down() -> str:
        msg = "provider down"
        raise TimeoutError(msg)

    with scripted(monkeypatch, [NO_LINK, down]):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert bundle.cr.status == "exploring"
    run = views.run_of(bundle)
    assert (run.stage, run.state) == ("explore", "failed")
    assert (run.error_kind or "").startswith("explorer:")
    assert any(e.type == "run_failed" for e in bundle.events)
    out = impact_view.impact(bundle)
    assert (out.state, out.reading) == ("failed", "failed")
    assert out.files  # the snapshot stored before the read still shows
    assert impact_view.can_explore_again(bundle)
    with scripted(monkeypatch, [NO_LINK, note_reply()]):
        await explore.explore(cr_id=cr_id)
    assert (await bundle_of(cr_id)).cr.status == "in_business_review"


async def test_two_invalid_replies_are_a_finding_and_the_cr_goes_on(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    outside = note_reply(lines=(1, 2))  # line 1 isn't in the function
    with scripted(
        monkeypatch, [NO_LINK, outside, note_reply(ref="acme/billing:nope#x")]
    ):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    assert bundle.cr.status == "in_business_review"
    assert any(e.reason == UNREADABLE for e in bundle.events)
    assert impact_view.impact(bundle).reading == "unreadable"


async def test_the_author_answer_sets_the_status_rescores_and_keeps_the_fingerprint(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply()]):
        await explore.explore(cr_id=cr_id)
    before = await bundle_of(cr_id)
    question = next(q for q in before.questions if q.key.startswith("code.author"))
    kenji = await person(world, "kenji")
    async with session_scope() as session:
        with pytest.raises(Refused) as refused:
            await answers.answer(
                session, kenji, question.id, AnswerIn(other_text="a vendor")
            )
        assert refused.value.status == 422
    pick = f"member:{world.people['kenji']}"
    async with session_scope() as session:
        await answers.answer(session, kenji, question.id, AnswerIn(option_id=pick))
    after = await bundle_of(cr_id)
    assert after.cr.fingerprint == before.cr.fingerprint
    assert after.risk is not None
    async with session_scope() as session:
        facts = await graph.impact_facts(
            session, world.project_id, paths=["app/commission/rates.py"]
        )
    assert [(a.status, a.person_id) for a in facts[0].authors] == [
        ("member", world.people["kenji"])
    ]
    assert after.facts  # owners now name kenji as Responsible
    responsible = [p for p in tabs.people(after) if p.raci == "responsible"]
    assert [p.person.id if p.person else None for p in responsible] == [
        world.people["kenji"]
    ]


async def test_a_dispute_in_business_review_waits_for_answers_again(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async with session_scope() as session:
        await profile.ensure_person(session, login="rui", app_role="editor", seen=False)
        await grant(session, world.org_id, world.project_id, "rui", ["Finance"])
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply(code_question(blocking=True))]):
        await explore.explore(cr_id=cr_id)
    bundle = await bundle_of(cr_id)
    question = next(
        q for q in bundle.questions if q.key == "finance.credits.per_invoice"
    )
    tomas, rui = await person(world, "tomas"), await person(world, "rui")
    async with session_scope() as session:
        await answers.answer(
            session, tomas, question.id, AnswerIn(option_id="per_invoice")
        )
    with scripted(monkeypatch, [NO_LINK, note_reply()]):  # the answer, read again
        await explore.explore(cr_id=cr_id)
    assert (await bundle_of(cr_id)).cr.status == "in_business_review"
    async with session_scope() as session:
        await answers.answer(session, rui, question.id, AnswerIn(option_id="per_deal"))
    assert moves(await bundle_of(cr_id))[-2:] == [
        "needs_clarification",
        "awaiting_answers",
    ]


async def test_the_same_cr_never_explores_twice_at_once(world: World) -> None:
    cr_id = await new_cr(world)
    assert await explore.enqueue(cr_id) is True
    assert await explore.enqueue(cr_id) is False
    async with session_scope() as session:
        assert cr_id in await explorations.waiting_crs(session)
