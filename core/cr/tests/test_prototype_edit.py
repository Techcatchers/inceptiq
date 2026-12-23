"""An edit doesn't spend PROTOLAB's one round: the guess it asked is
superseded with the old wording, so the re-simulation after the edit asks it again.
On ``test_prototype_job``'s world: the scratch Postgres, the test Redis and the real
sandbox."""

import pytest

from core.agents.testing import scripted_by_alias
from core.cr import cancel, prototype
from core.cr.tests.test_prototype_job import FP, World, box, compose, guessing, world
from core.db import session_scope
from core.db.repos import crs, profile, questions

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("k3"),  # k = 3, as written
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_an_edit_lets_the_re_simulation_ask_its_guess_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted_by_alias(monkeypatch, guessing()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        first = {q.key: q for q in await questions.list_questions(session, world.cr.id)}
        cr = await crs.get_cr(session, world.cr.id, for_update=True)
        assert cr is not None
        assert cr.status == "awaiting_answers"
        people = await profile.list_people(session, cr.org_id)
        sofia = next(p for p in people if p.login == "sofia")
        # disputed, so it stands through the edit and the frame's D2 still holds
        basis = first["comp.credit_basis"].id
        await questions.update_question(session, basis, status="disputed")
        await cancel.edit(session, cr, sofia, cr.text + " From 1 January 2027.")
    asked = first["rules.rate"]
    async with session_scope() as session:  # LOGIQ re-read it; back in review
        await crs.update_cr(session, world.cr.id, status="in_business_review")
    with scripted_by_alias(monkeypatch, guessing()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        every = await questions.list_questions(session, world.cr.id, superseded=True)
        cr = await crs.get_cr(session, world.cr.id)
    old = next(q for q in every if q.id == asked.id)
    again = [q for q in every if q.key == "rules.rate" and q.id != asked.id]
    assert old.status == "superseded"
    assert [(q.detector, q.status) for q in again] == [("guess_check", "asked")]
    assert cr is not None
    assert cr.status == "awaiting_answers"
