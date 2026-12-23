"""Step 2b's planning side (ADR 0016 §7 P3) with the model maps on (as LOGIQ 0.8.0
will have them; ``test_explore_plan_off`` is today's), the repositories in memory
(``store.Store``), the small synthetic planning graph and a scripted Linker: the
models' maps ride in the one call, a checked area is stored as a ``planning`` system
with its resolved line items and kept terms, ``link.plan`` holds the ranking, a
reply with no planning area goes to the variant, two refused replies search as
before, a reused link neither calls nor embeds again, and a planning area reaches
Impact's areas."""

import json
import uuid
from typing import Any, cast

import pytest

from core import llm
from core.agents.logiq.schemas import LinkArea, LinkerOutput
from core.agents.testing import scripted_by_alias
from core.cr import explore_link, explore_map, impact_areas
from core.cr.snapshot import Link, link
from core.cr.tests.fixture import person
from core.cr.tests.store import Store
from core.db import Session
from core.db.repos import plan as plan_repo
from core.integrations.registry import Registry
from core.knowledge import plan
from core.tests.planning import A, B, graph

pytestmark = pytest.mark.anyio
NO_SESSION = cast("Session", None)
ORG, PROJECT = uuid.uuid4(), uuid.uuid4()
SOFIA = person("sofia")
CALC = [f"{A}:line_item/{i}" for i in ("i3", "i4", "i5")]
FAST = "fast"  # the Linker's alias


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _Registry:
    def manifests(self) -> list[object]:
        return []


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA])
    memory.install(monkeypatch)
    memory.plan = graph()
    explore_map.configure(cast("Registry", _Registry()))
    return memory


def _reply(*areas: tuple[str, list[str]], terms: list[str]) -> str:
    return LinkerOutput(
        areas=[LinkArea(label=lb, refs=refs, why="It pays.") for lb, refs in areas],
        terms=terms,
    ).model_dump_json()


async def _explore(store: Store, text: str) -> tuple[str, int]:
    cr = await store.create_cr(
        NO_SESSION,
        org_id=ORG,
        project_id=PROJECT,
        owner_id=SOFIA.id,
        title="Commission",
        text=text,
        status="exploring",
        idempotency_key=None,
    )
    row = await store.start(NO_SESSION, ORG, cr.id)
    return cr.id, row.id


async def _link(store: Store, cr_id: str) -> Link:
    row = await store.start(NO_SESSION, ORG, cr_id)
    await explore_link.link_repos(cr_id, row.id, [], "t")
    stored = link(store.explorations[-1])
    assert stored is not None
    return stored


async def test_a_checked_area_picks_the_model_and_is_stored_with_its_line_items(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id, eid = await _explore(store, "Notes for the budget provision")
    reply = _reply(
        ("Working out the commission", ["Comp Model / CALC Commission"]),
        terms=["rate", "retrieval"],
    )
    with scripted_by_alias(monkeypatch, {FAST: [reply]}) as called:
        linked = await explore_link.link_repos(cr_id, eid, [], "t")
    assert called == [FAST]  # one call, planning only
    stored = linked.stored
    assert stored is not None
    assert stored.code == []  # planning never reaches the code's fusion
    assert linked.repos == {}
    [comp, budget] = stored.systems
    assert (comp.kind, comp.label, comp.version, comp.tier) == (
        "planning",
        "Comp Model",
        "v1",
        "full",
    )
    assert comp.areas[0].refs == ["Comp Model / CALC Commission"]
    assert comp.areas[0].resolved == CALC
    assert (comp.terms, comp.terms_dropped) == (["rate"], 1)  # not the model's word
    assert (budget.areas, budget.terms) == ([], [])
    assert stored.commits == {A: "v1", B: "v9"}  # reused at the models' versions
    assert stored.plan is not None
    assert (stored.plan.chosen_by, stored.plan.variant) == ("areas", None)
    assert stored.plan.models == [A]  # the text alone would pick the Budget Model
    assert stored.plan.items[:3] == CALC
    assert link(store.explorations[-1]) == stored
    # Impact shows planning areas since 25 Nov (ADR 0016 §7, amended)
    [area] = impact_areas.areas_out(store.explorations[-1], [], {}, {0: CALC})
    assert (area.n, area.kinds, area.line_items) == (0, ["planning"], CALC)


async def test_the_models_maps_ride_in_the_one_call_as_data(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id, eid = await _explore(store, "Change the commission rate")
    seen: list[Any] = []
    real = llm.acompletion

    async def spy(alias: str, **kwargs: Any) -> Any:
        seen.append(kwargs["messages"])
        return await real(alias, **kwargs)

    with scripted_by_alias(monkeypatch, {FAST: [_reply(terms=[])]}):
        monkeypatch.setattr(llm, "acompletion", spy)
        await explore_link.link_repos(cr_id, eid, [], "t")
    sent = json.dumps(seen)
    assert '<map kind=\\"planning\\" system=\\"Comp Model\\" version=\\"v1\\"' in sent
    assert "Basis \\u00b7 Number = DAT Sales.Amount at Close" in sent


async def test_a_reply_with_no_planning_area_goes_to_the_variant(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id, eid = await _explore(store, "Change the basis")
    with scripted_by_alias(monkeypatch, {FAST: [_reply(terms=["headline"])]}):
        linked = await explore_link.link_repos(cr_id, eid, [], "t")
    assert linked.stored is not None
    chosen = linked.stored.plan
    assert chosen is not None
    assert chosen.variant == plan.LINK_VARIANT
    if plan.LINK_VARIANT == "B":
        assert (chosen.chosen_by, chosen.models) == ("text", [A])
        assert f"{A}:line_item/i7" in chosen.items  # Headline, the Linker's term
    else:
        assert (chosen.chosen_by, chosen.models, chosen.items) == ("none", [], [])


async def test_two_refused_replies_rank_as_before(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id, eid = await _explore(store, "Change the basis")
    with scripted_by_alias(monkeypatch, {FAST: ["not json", "still not json"]}):
        linked = await explore_link.link_repos(cr_id, eid, [], "t")
    stored = linked.stored
    assert stored is not None
    assert stored.state == "text_only"
    assert stored.plan is not None
    today = plan.search(graph(), "Change the basis")
    assert (stored.plan.variant, stored.plan.items) == (
        None,
        [i.ref for i in today.items],
    )


async def test_the_query_is_embedded_once_and_a_reused_link_neither_calls_nor_embeds(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    explore_map.configure(cast("Registry", _Registry()), plan_embeddings=True)
    embedded: list[list[str]] = []
    notes = next(it.node_id for it in store.plan.items if it.object == B)

    async def embed(texts: list[str]) -> list[list[float]]:
        embedded.append(texts)
        return [[0.1, 0.2]]

    async def nearest(*_: object, **__: object) -> list[tuple[int, float]]:
        return [(notes, 0.99)]  # nearest is another model's line item

    monkeypatch.setattr(llm, "embed", embed)
    monkeypatch.setattr(plan_repo, "nearest", nearest)
    cr_id, eid = await _explore(store, "Change the commission rate")
    reply = _reply(
        ("Paying the rate", ["Comp Model / CALC Commission / Rate"]), terms=[]
    )
    with scripted_by_alias(monkeypatch, {FAST: [reply]}):
        await explore_link.link_repos(cr_id, eid, [], "t")
    first = link(store.explorations[-1])
    assert first is not None
    assert first.plan is not None
    assert embedded == [["Change the commission rate"]]
    assert first.plan.models == [A]  # an embedding never adds a model
    assert first.plan.items[0] == f"{A}:line_item/i4"
    with scripted_by_alias(monkeypatch, {FAST: []}):  # a call would run out
        again = await _link(store, cr_id)
    assert len(embedded) == 1
    assert (again.plan, again.agent_run_id) == (first.plan, first.agent_run_id)


async def test_no_planning_model_stores_no_plan(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.plan = store.plan.model_copy(update={"models": [], "items": []})
    cr_id, eid = await _explore(store, "Change the commission rate")
    with scripted_by_alias(monkeypatch, {FAST: []}):  # nothing to link: no call
        linked = await explore_link.link_repos(cr_id, eid, [], "t")
    assert (linked.stored, store.explorations[-1].link) == (None, None)
