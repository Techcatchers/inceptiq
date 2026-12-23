"""LOGIQ 0.12.0 through the explore job (real Postgres and Redis, a fake sync, a
scripted model): the Clarifier's held questions reach the Explorer on the card; one the
code settles is never asked and says so in the Conversation, one it doesn't is asked
with the lines that show its choice, and a held question with no verdict is asked."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue

from core import queue
from core.agents.logiq.tests.cr1042 import REPLY
from core.agents.testing import scripted
from core.cr import explore, explore_read
from core.cr.bundle import LOGIQ, Bundle, load
from core.cr.tests.explore_world import NET, NO_LINK, World, connect, make_world, new_cr
from core.db import session_scope
from core.db.cr_rows import NewEvent
from core.db.repos import crs
from core.tests.conftest import remote

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["remote"]  # the synthetic repo fixture
HELD = cast("list[JsonValue]", REPLY["ambiguities"])[:3]
BY, AMENDED, CREDITS = (str(cast("dict[str, object]", h)["key"]) for h in HELD)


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


async def test_the_code_settles_one_held_question_and_the_rest_are_asked(
    world: World, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    await connect(world, remote[0])
    cr_id = await new_cr(world)
    # the Clarifier's finding, as understand writes it
    async with session_scope() as session:
        await crs.add_event(
            session,
            world.org_id,
            cr_id,
            NewEvent(
                type="finding",
                actor=LOGIQ,
                data={
                    "text": "held",
                    "understood": "Pay 8%",
                    explore_read.HELD_QUESTIONS: HELD,
                },
            ),
        )
    reply = {
        "notes": [
            {"ref": NET, "changes": "likely", "why": "It nets credits.", "lines": [9]}
        ],
        "ambiguities": [],
        "held": [
            {
                "key": CREDITS,
                "ask": False,
                "why": "It nets applied credits.",
                "ref": NET,
                "lines": [11, 12],
            },
            {
                "key": AMENDED,
                "ask": True,
                "why": "The code reads no amendment.",
                "ref": NET,
                "lines": [9],
            },
        ],
    }
    with scripted(monkeypatch, [NO_LINK, json.dumps(reply)]) as calls:
        await explore.explore(cr_id=cr_id)
    sent = str(calls[-1])
    assert all(key in sent for key in (BY, AMENDED, CREDITS))  # on the Explorer's card
    bundle = await bundle_of(cr_id)
    asked = {q.key: q for q in bundle.questions}
    assert CREDITS not in asked  # settled by the code: nobody is asked
    assert {BY, AMENDED} <= set(asked)  # no verdict, and a real choice: asked
    code = asked[AMENDED].given_against.get("code")
    assert isinstance(code, dict)
    assert code.get("lines") == [9]
    assert asked[BY].given_against == {}
    said = [e.reason or "" for e in bundle.events if e.type == "finding"]
    assert any(s.startswith("I didn't ask “Do customer credits") for s in said)
    explored = next(e for e in reversed(bundle.events) if e.type == "explored")
    dropped = explored.data.get(explore_read.HELD_DROPPED)
    assert isinstance(dropped, list)
    assert [d.get("key") for d in dropped if isinstance(d, dict)] == [CREDITS]
    assert bundle.cr.status == "awaiting_answers"
