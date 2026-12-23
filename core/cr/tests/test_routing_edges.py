"""ADR 0010's edges: a department the requester holds, a full cap, the
behaviour approval across a stated answer's approval, ratify by status, an existing
CR, and what never reaches a log or LOGIQ. Repositories in memory, a scripted model."""

import json

import pytest

from core.cr import answers, departments, loop, ratify, reread, views
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.schemas import AnswerIn
from core.cr.tests.fixture import DEPTS, holding, member_of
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
)
from core.cr.tests.store import Store
from core.db.cr_rows import NewEvent
from core.logging import captured
from core.risk.routing import PER_PERSON

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked
D1, D2, D3, D4 = (
    "comp.policy.by",
    "crm.deal.amendments",
    "finance.credits.reduce_basis",
    "comp.quota.threshold",
)
PICKS = {D1: "close", D2: "amended", D3: "applied", D4: "accelerator"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


async def stated(store: Store, monkeypatch: pytest.MonkeyPatch) -> str:
    cr_id = await understood(monkeypatch)
    for key, pick in PICKS.items():
        await answers.answer(
            NO_SESSION, SOFIA, qid(store, cr_id, key), AnswerIn(option_id=pick)
        )
    await answers.answer(
        NO_SESSION, SOFIA, qid(store, cr_id, "comp.scope"), AnswerIn(option_id="change")
    )
    return cr_id


# -- departments the requester holds ------------------------------------------------


async def test_mentioning_a_department_the_requester_holds_leaves_their_questions(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.people[0] = holding(SOFIA, *FINANCE)
    cr_id = await understood(monkeypatch)
    before = routes(store, cr_id)
    assert before[D1] == ("asked", "Finance", [SOFIA.id])
    await departments.mention(NO_SESSION, store.crs[cr_id], [to(FINANCE)])
    assert routes(store, cr_id) == before


async def test_a_mention_leaves_stated_and_decided_questions_alone(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, D1)
    await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    _, done = await departments.mention(NO_SESSION, store.crs[cr_id], [to(FINANCE)])
    assert d1 not in done[0]["asked"]  # type: ignore[index, operator]
    assert routes(store, cr_id)[D1] == ("stated", "Finance", [SOFIA.id])
    with pytest.raises(Refused) as refused:  # Ask on a stated answer: 409
        await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert refused.value.status == 409


# -- the per-person cap -------------------------------------------------------------


async def test_a_full_cap_holds_an_ask_in_routed_and_reroute_keeps_the_department(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    template = store.questions[qid(store, cr_id, "comp.scope")]
    fillers: list[str] = []
    for i in range(PER_PERSON):
        filler = template.model_copy(
            update={
                "id": f"{cr_id}-F{i}",
                "key": f"filler.{i}",
                "status": "asked",
                "routed_to": [LENA.id],
            }
        )
        store.questions[filler.id] = filler
        fillers.append(filler.id)
    d1 = qid(store, cr_id, D1)
    for gone in (TOMAS, PRIYA):  # Lena alone signs off for Finance now
        store.people.remove(gone)
    out = await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert (out.status, [p.id for p in out.routed_to]) == ("routed", [LENA.id])
    await loop.reroute(NO_SESSION, store.crs[cr_id], actor="person:x")
    assert routes(store, cr_id)[D1][0] == "routed"  # still held, not re-proposed
    store.questions[fillers[0]] = store.questions[fillers[0]].model_copy(
        update={"status": "confirmed"}
    )
    await loop.reroute(NO_SESSION, store.crs[cr_id], actor="person:x")
    assert routes(store, cr_id)[D1] == ("asked", "Finance", [LENA.id])


# -- stated, approved, the behaviour approval ---------------------------------------


async def approve_behaviour(store: Store, cr_id: str) -> None:
    cr = store.crs[cr_id]
    await store.add_event(
        NO_SESSION,
        cr.org_id,
        cr_id,
        NewEvent(
            type="behaviour_approved",
            actor=f"person:{SOFIA.id}",
            data={"fingerprint": cr.fingerprint},
        ),
    )


async def test_approving_with_the_same_answer_keeps_the_behaviour_approval(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    await approve_behaviour(store, cr_id)
    for key, who in ((D1, LENA), (D2, AISHA), (D3, TOMAS)):
        await answers.answer(
            NO_SESSION, who, qid(store, cr_id, key), AnswerIn(option_id=PICKS[key])
        )
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert views.approval(bundle) is not None


async def test_approving_with_another_answer_resets_the_behaviour_approval(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    await approve_behaviour(store, cr_id)
    await answers.answer(
        NO_SESSION, TOMAS, qid(store, cr_id, D3), AnswerIn(option_id="none")
    )
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert views.approval(bundle) is None


async def test_a_stated_answer_never_disputes_but_two_authorities_who_differ_do(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, D1)
    await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    out = await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    assert out.status == "stated"
    one = await answers.answer(NO_SESSION, PRIYA, d1, AnswerIn(option_id="booking"))
    assert one.status == "confirmed"  # differs from the requester: no dispute
    two = await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    assert two.status == "disputed"  # two authorities differ


# -- ratify -------------------------------------------------------------------------


async def test_ratify_asks_by_status_never_while_clarifying(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    for status in sorted(ratify.CLARIFYING):
        for q in store.questions.values():
            if q.status == "stated":
                store.questions[q.id] = q.model_copy(
                    update={"routed_to": [SOFIA.id], "asked_at": None}
                )
        cr = await store.update_cr(NO_SESSION, cr_id, status=status)
        assert await ratify.ask(NO_SESSION, cr) == [], status
        assert all(
            q.routed_to == [SOFIA.id]
            for q in store.questions.values()
            if q.status == "stated"
        )
    cr = await store.update_cr(NO_SESSION, cr_id, status="in_business_review")
    assert len(await ratify.ask(NO_SESSION, cr)) == 4
    assert await ratify.ask(NO_SESSION, cr) == []  # once: not asked again


async def test_a_stated_answer_nobody_could_approve_is_asked_once_someone_holds_it(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = store.people.index(AISHA)
    store.people[at] = member_of("aisha", "Sales Ops")  # in Sales Ops, no sign-off
    cr_id = await stated(store, monkeypatch)
    assert routes(store, cr_id)[D2] == ("stated", "Sales Ops", [])
    bundle = await load(NO_SESSION, store.crs[cr_id])
    kinds = [c.kind for c in views.for_you(bundle, SOFIA.id).cards]
    assert "no_sign_off" in kinds
    store.people[at] = AISHA
    await ratify.ask(NO_SESSION, store.crs[cr_id])
    assert routes(store, cr_id)[D2][2] == [AISHA.id]


# -- an existing CR -----------------------------------------------------------------


async def test_an_existing_cr_keeps_its_open_questions_and_asks_requester_first(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, D1)
    # a question as the old routing wrote it: asked straight to its role's holder
    store.questions[d1] = store.questions[d1].model_copy(
        update={"status": "asked", "routed_to": [LENA.id]}
    )
    assert store.crs[cr_id].auto_route_departments == []
    before = routes(store, cr_id)
    await loop.reroute(NO_SESSION, store.crs[cr_id], actor="person:x")
    assert routes(store, cr_id) == before
    out = await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    assert out.status == "confirmed"


# -- what never reaches a log or LOGIQ ----------------------------------------------

SECRET = "ZZ-REPLY-MARKER-91"


async def test_no_log_line_carries_answer_or_reply_text(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    with captured() as logs:
        cr_id = await understood(monkeypatch)
        d1 = qid(store, cr_id, D1)
        await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
        await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(other_text=SECRET))
        await departments.mention(NO_SESSION, store.crs[cr_id], [to(FINANCE)])
    assert logs
    assert SECRET not in json.dumps(logs, default=str)


async def test_mentions_never_join_logiqs_input(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    cr = store.crs[cr_id]
    _, mentions = await departments.mention(NO_SESSION, cr, [to(FINANCE)])
    await store.add_event(
        NO_SESSION,
        cr.org_id,
        cr_id,
        NewEvent(
            type="message",
            actor=f"person:{SOFIA.id}",
            data={"text": SECRET, "mentions": mentions},
        ),
    )
    replies = [r for _, r in reread.owner_replies(cr, store.events)]
    assert [r.text for r in replies] == [SECRET]
    assert not any(
        "mention" in str(vars(r)) or str(DEPTS["Finance"].id) in str(vars(r))
        for r in replies
    )


async def test_the_requesters_answers_are_not_replies(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    await answers.answer(
        NO_SESSION, SOFIA, qid(store, cr_id, D1), AnswerIn(option_id="close")
    )
    assert reread.owner_replies(store.crs[cr_id], store.events) == []
