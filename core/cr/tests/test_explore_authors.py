"""The author question end to end (ADR 0007 §5), on the scratch Postgres with a scripted
model: each option writes its status, and answering it leaves the owner's behaviour
approval in place (the fingerprint doesn't move)."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from core import queue
from core.agents.testing import scripted
from core.cr import answers, explore, views
from core.cr.bundle import as_person
from core.cr.schemas import AnswerIn
from core.cr.tests.explore_world import (
    NO_LINK,
    World,
    connect,
    make_world,
    new_cr,
    note_reply,
)
from core.cr.tests.fixture import NAMES
from core.cr.tests.test_explore import bundle_of, person
from core.db import session_scope
from core.db.cr_rows import NewEvent
from core.db.repos import crs, graph
from core.tests.conftest import remote

__all__ = ["remote"]  # the synthetic repo fixture
pytestmark = [pytest.mark.anyio, pytest.mark.integration]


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


async def explored(
    world: World,
    tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    names: tuple[str, ...] = NAMES,
) -> str:
    await connect(world, tree)
    cr_id = await new_cr(world, auto_route=names)
    with scripted(monkeypatch, [NO_LINK, note_reply()]):
        await explore.explore(cr_id=cr_id)
    return cr_id


async def test_by_default_the_author_question_is_proposed_to_the_requester(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0010 §1, answer 4: the dev lead's fact, proposed like the rest."""
    cr_id = await explored(world, remote[0], monkeypatch, names=())
    bundle = await bundle_of(cr_id)
    question = next(q for q in bundle.questions if q.key.startswith("code.author"))
    named = (
        bundle.departments[question.department_id] if question.department_id else None
    )
    assert (question.status, named and named.name, question.routed_to) == (
        "proposed",
        "Engineering",
        [world.people["sofia"]],
    )


@pytest.mark.parametrize(
    ("option", "status", "member"),
    [
        ("member", "member", True),
        ("external_accountable", "external_accountable", False),
        ("external_not_accountable", "external_not_accountable", False),
    ],
)
async def test_each_author_option_writes_its_status(
    world: World,
    remote: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    option: str,
    status: str,
    member: bool,
) -> None:
    cr_id = await explored(world, remote[0], monkeypatch)
    question = next(
        q for q in (await bundle_of(cr_id)).questions if q.key.startswith("code.author")
    )
    pick = f"member:{world.people['kenji']}" if member else option
    kenji = await person(world, "kenji")
    async with session_scope() as session:
        out = await answers.answer(
            session, kenji, question.id, AnswerIn(option_id=pick)
        )
    assert out.status == "confirmed"
    async with session_scope() as session:
        facts = await graph.impact_facts(
            session, world.project_id, paths=["app/commission/rates.py"]
        )
    expected = world.people["kenji"] if member else None
    assert [(a.status, a.person_id) for a in facts[0].authors] == [(status, expected)]


async def test_an_author_answer_keeps_the_behaviour_approval(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await explored(world, remote[0], monkeypatch)
    before = await bundle_of(cr_id)
    assert before.cr.fingerprint is not None
    async with session_scope() as session:
        await crs.add_event(
            session,
            before.cr.org_id,
            cr_id,
            NewEvent(
                type="behaviour_approved",
                actor=as_person(world.people["sofia"]),
                reason="Approved the behaviour",
                data={"fingerprint": before.cr.fingerprint},
            ),
        )
    assert views.approval(await bundle_of(cr_id)) is not None
    question = next(q for q in before.questions if q.key.startswith("code.author"))
    kenji = await person(world, "kenji")
    async with session_scope() as session:
        await answers.answer(
            session, kenji, question.id, AnswerIn(option_id="external_accountable")
        )
    after = await bundle_of(cr_id)
    assert after.cr.fingerprint == before.cr.fingerprint
    assert views.approval(after) is not None  # still approved
    assert after.risk is not None  # re-scored, as the owners changed
    assert after.cr.status == "in_business_review"
