"""ADR 0016 §7's cut line 2, the kill switch (``SEND_MODEL_MAPS`` off): the
Linker call holds no model map, no planning system is stored, and ``link.plan`` is
today's split, stored for PROTOLAB to read by ref all the same."""

import json
from datetime import UTC, datetime

import pytest

from core.agents.logiq.schemas import FunctionNote
from core.agents.testing import scripted
from core.cr import explore, explore_plan, explore_read
from core.cr.explore_read import Reading
from core.cr.snapshot import link
from core.cr.tests.store import Store
from core.cr.tests.test_explore_link import LINKED, REPO, new_cr, store
from core.db.cr_rows import RunResult
from core.knowledge import plan
from core.tests.planning import A, B, graph

__all__ = ["store"]  # the lyrics world's fixture
pytestmark = pytest.mark.anyio
GET = "lyrics/lyrics.py#SongLyrics::get_lyrics"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _read(_card: object, _found: object, **__: object) -> Reading:
    """The Explorer reads ``GET`` as likely to change."""
    note = FunctionNote.model_validate(
        {"ref": f"{REPO}:{GET}", "changes": "likely", "why": "It finds.", "lines": [2]}
    )
    return Reading(
        notes=[note], run=(datetime.now(UTC), RunResult(outcome="ok")), sent=1
    )


async def test_with_the_maps_off_the_call_holds_no_model_and_today_is_stored(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_plan, "SEND_MODEL_MAPS", False)  # the kill switch
    store.plan = graph()
    monkeypatch.setattr(explore_read, "read", _read)
    text = "Change the commission basis"
    cr_id = await new_cr(store, text)
    with scripted(monkeypatch, [LINKED]) as calls:
        await explore.explore(cr_id=cr_id)
    sent = json.dumps(
        calls[0]["messages"][-1]
    )  # the request; the instruction names the tag
    assert '<map repo=\\"acme/lyrics\\"' in sent
    assert '<map kind=\\"planning\\"' not in sent
    assert "Comp Model" not in sent
    stored = link(store.explorations[-1])
    assert stored is not None
    assert [s.kind for s in stored.systems] == ["code"]
    assert stored.commits[A] == "v1"  # pinned unsent: a re-sync re-ranks
    today = plan.search(graph(), text)
    assert stored.plan is not None
    assert (stored.plan.chosen_by, stored.plan.variant) == ("text", None)
    assert stored.plan.models == [m.object for m in today.models] == [A]
    assert stored.plan.items == [i.ref for i in today.items]


def test_with_the_maps_off_no_model_map_is_rendered_but_each_version_is_pinned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert explore_plan.maps(graph(), [])  # on: every model's map goes
    monkeypatch.setattr(explore_plan, "SEND_MODEL_MAPS", False)  # the kill switch
    assert explore_plan.maps(graph(), []) == []
    assert explore_plan.pinned([], graph()) == {A: "v1", B: "v9"}
