"""Requester-first routing (ADR 0010 §1, §2, ADR 0014 §3, §5): who LOGIQ's questions go
to, by the department the Matcher picked for each area; the requester's Ask, a tag
that rerouting never undoes, and @mentions of departments and people. Repositories in
memory (the Matcher's cache as the old roles had it) and a scripted model."""

import pytest
from pydantic import JsonValue

from core.cr import departments, loop, tabs, views
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.for_you import MentionedCard, NoSignOffCard
from core.cr.schemas import DepartmentRef
from core.cr.tests.fixture import DEPTS, NAMES, dept, holding, member_of
from core.cr.tests.routing_world import (
    AISHA,
    FINANCE,
    LENA,
    NO_SESSION,
    PRIYA,
    SOFIA,
    TOMAS,
    make_store,
    qid,
    routes,
    to,
    understood,
    who,
)
from core.cr.tests.store import Store
from core.db.cr_rows import NewEvent
from core.logging import captured

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked


def reply(text: str, mentions: list[JsonValue]) -> NewEvent:
    """The owner's reply as ``post_cr_message`` stores it."""
    return NewEvent(
        type="message",
        actor=f"person:{SOFIA.id}",
        data={"text": text, "mentions": mentions},
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


async def test_by_default_rule_questions_are_proposed_and_intent_is_asked(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    me = [SOFIA.id]
    assert routes(store, cr_id) == {
        "comp.policy.by": ("proposed", "Finance", me),
        "crm.deal.amendments": ("proposed", "Sales Ops", me),
        "finance.credits.reduce_basis": ("proposed", "Finance", me),
        "comp.quota.threshold": ("proposed", "Finance", me),
        "comp.scope": ("asked", None, me),
    }
    assert store.crs[cr_id].status == "awaiting_answers"
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert views.for_you(bundle, LENA.id).cards[0].kind == "nothing"
    cards = views.for_you(bundle, SOFIA.id).cards
    assert [c.kind for c in cards[:5]] == ["question"] * 5  # the cap of 5
    assert views.cr_out(bundle, SOFIA.id).auto_route_departments == []


async def test_finance_picked_sends_finance_rules_straight_and_proposes_the_rest(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch, FINANCE)
    got = routes(store, cr_id)
    finance = [LENA.id, TOMAS.id, PRIYA.id]  # a department means its sign-off people
    assert got["finance.credits.reduce_basis"] == ("asked", "Finance", finance)
    assert got["comp.policy.by"] == ("asked", "Finance", finance)
    assert got["crm.deal.amendments"] == ("proposed", "Sales Ops", [SOFIA.id])
    assert got["comp.scope"] == ("asked", None, [SOFIA.id])
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert views.cr_out(bundle, SOFIA.id).auto_route_departments == [
        DepartmentRef(id=DEPTS["Finance"].id, name="Finance")
    ]


async def test_intent_stays_the_requesters_even_where_its_area_has_a_department(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0010 decision 2: LOGIQ's ``decides`` routes, not the
    area's pick alone. Intent goes to the requester with Finance picked and
    auto-routed; a rule in the same area goes to Finance."""
    store.areas["comp.scope"] = dept("Finance")  # the intent question's area
    cr_id = await understood(monkeypatch, FINANCE)
    got = routes(store, cr_id)
    assert got["comp.scope"] == ("asked", None, [SOFIA.id])
    assert got["comp.policy.by"] == ("asked", "Finance", [LENA.id, TOMAS.id, PRIYA.id])
    asked = {q.key: q for q in store.questions.values() if q.cr_id == cr_id}
    assert asked["comp.scope"].routing_reason == "comp.scope is the requester's"


async def test_a_member_who_doesnt_sign_off_is_never_asked(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    kai = member_of("kai", "Finance")
    store.people.append(kai)
    cr_id = await understood(monkeypatch, FINANCE)
    assert kai.id not in routes(store, cr_id)["comp.policy.by"][2]


async def test_an_area_with_no_department_goes_to_the_requester(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.areas["comp.policy"] = None  # the Matcher said none, or ambiguous
    cr_id = await understood(monkeypatch, FINANCE)
    assert routes(store, cr_id)["comp.policy.by"] == ("asked", None, [SOFIA.id])


async def test_every_department_picked_still_asks_intent_of_the_requester(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch, NAMES)
    assert routes(store, cr_id)["comp.scope"] == ("asked", None, [SOFIA.id])
    assert routes(store, cr_id)["crm.deal.amendments"][2] == [AISHA.id]


async def test_a_requester_signing_off_decides_with_authority(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.people[0] = holding(SOFIA, "Finance")
    cr_id = await understood(monkeypatch)
    assert routes(store, cr_id)["comp.policy.by"] == ("asked", "Finance", [SOFIA.id])


async def test_ask_sends_a_proposal_to_every_sign_off_person_of_the_department(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    out = await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert (out.status, out.department) == (
        "asked",
        DepartmentRef(id=DEPTS["Finance"].id, name="Finance"),
    )
    assert {p.id for p in out.routed_to} == {LENA.id, TOMAS.id, PRIYA.id}
    assert out.can_ask_department  # not answered yet: the requester may redirect
    event = store.events[-1]
    assert (event.type, event.data) == (
        "department_asked",
        {"question_id": d1, "department_id": str(DEPTS["Finance"].id)},
    )
    bundle = await load(NO_SESSION, store.crs[cr_id])
    shown = [e for e in tabs.conversation(bundle, SOFIA.id) if e.type == event.type]
    assert [q.id for q in shown[0].questions] == [d1]
    intent = qid(store, cr_id, "comp.scope")
    tagged = await departments.ask(NO_SESSION, SOFIA, intent, to(["Sales Ops"]))
    assert (tagged.department, [p.id for p in tagged.routed_to]) == (
        DepartmentRef(id=DEPTS["Sales Ops"].id, name="Sales Ops"),
        [AISHA.id],
    )


async def test_ask_refusals(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    with pytest.raises(Refused) as not_owner:
        await departments.ask(NO_SESSION, LENA, d1, to(FINANCE))
    assert not_owner.value.status == 403
    for unknown in (to(["Operations"]), who(SOFIA)):  # nobody's in Operations; herself
        with pytest.raises(Refused) as outside:
            await departments.ask(NO_SESSION, SOFIA, d1, unknown)
        assert outside.value.status == 422
    store.people[0] = holding(SOFIA, *FINANCE)
    with pytest.raises(Refused) as holds:
        await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert holds.value.status == 422
    store.people[0] = SOFIA
    store.questions[d1] = store.questions[d1].model_copy(update={"status": "confirmed"})
    with pytest.raises(Refused) as decided:
        await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert decided.value.status == 409


async def test_asking_a_department_nobody_signs_off_for_tells_the_owner(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    ops = member_of("olu", "Operations")
    store.people.append(ops)
    cr_id = await understood(monkeypatch)
    d2 = qid(store, cr_id, "crm.deal.amendments")
    out = await departments.ask(NO_SESSION, SOFIA, d2, to(["Operations"]))
    assert (out.status, out.routed_to) == ("routed", [])
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assign = [
        c for c in views.for_you(bundle, SOFIA.id).cards if isinstance(c, NoSignOffCard)
    ]
    assert [(c.department.name, c.question_labels) for c in assign] == [
        ("Operations", ["D2"])
    ]


async def test_a_tag_and_a_proposal_survive_a_reroute(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    intent = qid(store, cr_id, "comp.scope")
    at = store.people.index(AISHA)
    store.people[at] = AISHA.model_copy(update={"signs_off": []})
    await departments.ask(NO_SESSION, SOFIA, intent, to(["Sales Ops"]))
    store.people[at] = AISHA
    before = routes(store, cr_id)
    await loop.reroute(NO_SESSION, store.crs[cr_id], actor="person:x")
    after = routes(store, cr_id)
    assert after["comp.scope"] == ("asked", "Sales Ops", [AISHA.id])
    assert {k: v for k, v in after.items() if k != "comp.scope"} == {
        k: v for k, v in before.items() if k != "comp.scope"
    }


async def test_a_mention_asks_its_departments_waiting_questions_as_ask_does(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    cr = store.crs[cr_id]
    with captured() as logs:
        _, done = await departments.mention(NO_SESSION, cr, [to(FINANCE), who(AISHA)])
    d1, d3, d4 = (
        qid(store, cr_id, k)
        for k in (
            "comp.policy.by",
            "finance.credits.reduce_basis",
            "comp.quota.threshold",
        )
    )
    d2 = qid(store, cr_id, "crm.deal.amendments")
    assert done == [
        {"department_id": str(DEPTS["Finance"].id), "asked": [d1, d3, d4]},
        {"person_id": str(AISHA.id), "asked": [d2]},
    ]
    finance = [LENA.id, TOMAS.id, PRIYA.id]
    got = routes(store, cr_id)
    assert got["comp.policy.by"] == ("asked", "Finance", finance)
    assert got["finance.credits.reduce_basis"] == ("asked", "Finance", finance)
    assert got["crm.deal.amendments"] == ("asked", "Sales Ops", [AISHA.id])  # assigned
    assert store.questions[d2].assignee_id == AISHA.id
    assert got["comp.scope"][1:] == (None, [SOFIA.id])  # not Finance's
    lines = [
        line
        for line in logs
        if line["event"] in {"cr.department_mentioned", "cr.person_mentioned"}
    ]
    assert [(m["event"], m["attrs"]) for m in lines] == [
        ("cr.department_mentioned", {"kind": "department", "asked": 3}),
        ("cr.person_mentioned", {"asked": 1}),
    ]
    assert all("text" not in m for m in lines)
    assert "aisha" not in str(logs).lower()  # never a login or a name


async def test_a_mention_that_asks_nothing_gives_every_holder_a_card(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    ops = member_of("olu", "Operations")
    store.people.append(ops)
    cr_id = await understood(monkeypatch, FINANCE)  # Finance was asked directly
    cr = store.crs[cr_id]
    _, mentions = await departments.mention(
        NO_SESSION, cr, [to(FINANCE), to(["Operations"])]
    )
    await store.add_event(
        NO_SESSION, cr.org_id, cr_id, reply("Can you look?", mentions)
    )
    before = routes(store, cr_id)
    bundle = await load(NO_SESSION, store.crs[cr_id])
    priya = views.for_you(bundle, PRIYA.id).cards
    assert priya[0].kind == "question"  # never the focus while a question waits
    card = next(c for c in priya if isinstance(c, MentionedCard))
    assert (card.department, card.person, card.text, card.by.id) == (
        DepartmentRef(id=DEPTS["Finance"].id, name="Finance"),
        None,
        "Can you look?",
        SOFIA.id,
    )
    assert "mentioned" in [c.kind for c in views.for_you(bundle, LENA.id).cards]
    assert "mentioned" not in [c.kind for c in views.for_you(bundle, AISHA.id).cards]
    owner = views.for_you(bundle, SOFIA.id).cards
    assert ("Operations", []) in [
        (c.department.name, c.question_labels)
        for c in owner
        if isinstance(c, NoSignOffCard)
    ]
    olu = views.for_you(bundle, ops.id).cards  # in Operations, no one signs off
    assert [c.kind for c in olu] == ["mentioned"]
    assert routes(store, cr_id) == before  # nothing decided, nothing re-routed
    entry = [e for e in tabs.conversation(bundle, SOFIA.id) if e.mentions]
    assert [(m.department, m.person, m.asked) for m in entry[0].mentions] == [
        (DepartmentRef(id=DEPTS["Finance"].id, name="Finance"), None, []),
        (DepartmentRef(id=DEPTS["Operations"].id, name="Operations"), None, []),
    ]
