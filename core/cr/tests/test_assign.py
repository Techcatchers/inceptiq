"""Assignment and who may answer (ADR 0014 §3, §5): a sign-off person hands their
department's question to a member, who then decides for it; the rest of the department
can't answer; the requester's person tag assigns too. Repositories in memory and a
scripted model."""

import pytest

from core.cr import answers, department_cards, departments
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.question_view import question_out
from core.cr.schemas import AnswerIn
from core.cr.tests.fixture import member_of
from core.cr.tests.routing_world import (
    AISHA,
    FINANCE,
    LENA,
    NO_SESSION,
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
from core.logging import captured

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked
KAI = member_of("kai", "Finance")
"""In Finance, signing off for nothing."""
BEN = member_of("ben", "Finance")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    made = make_store(monkeypatch)
    made.people += [KAI, BEN]
    return made


async def test_a_sign_off_person_assigns_and_the_assignee_decides(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch, FINANCE)
    d1 = qid(store, cr_id, "comp.policy.by")
    bundle = await load(NO_SESSION, store.crs[cr_id])
    q = next(x for x in bundle.questions if x.id == d1)
    assert question_out(bundle, q, LENA.id).can_assign
    assert not question_out(bundle, q, KAI.id).can_assign  # not a sign-off person
    with pytest.raises(Refused) as member:
        await answers.answer(NO_SESSION, KAI, d1, AnswerIn(option_id="close"))
    assert member.value.status == 403  # the rest of the department waits
    with captured() as logs:
        out = await departments.assign_to(NO_SESSION, LENA, d1, KAI.id)
    assert out.assignee is not None
    assert (out.status, out.assignee.id, [p.id for p in out.routed_to]) == (
        "asked",
        KAI.id,
        [KAI.id],
    )
    event = store.events[-1]
    assert (event.type, event.data["assignee"], event.data["question_id"]) == (
        "question_assigned",
        str(KAI.id),
        d1,
    )
    assert event.data["tagged"] is False  # an Assign makes nobody a signer
    assigned = [line for line in logs if line["event"] == "question.assigned"]
    assert len(assigned) == 1
    assert "kai" not in str(logs).lower()
    decided = await answers.answer(NO_SESSION, KAI, d1, AnswerIn(option_id="close"))
    assert decided.status == "confirmed"
    with pytest.raises(Refused) as other:
        await answers.answer(NO_SESSION, BEN, d1, AnswerIn(option_id="close"))
    assert other.value.status == 403


async def test_assign_refusals(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    cr_id = await understood(monkeypatch, FINANCE)
    d1 = qid(store, cr_id, "comp.policy.by")
    intent = qid(store, cr_id, "comp.scope")
    cases = [
        (KAI, d1, BEN, 403),  # Kai doesn't sign off for Finance
        (LENA, d1, AISHA, 422),  # Aisha isn't in Finance
        (LENA, intent, KAI, 422),  # the requester's own question: no department
        (LENA, d1, SOFIA, 422),  # the requester herself
    ]
    for caller, question, person, status in cases:
        with pytest.raises(Refused) as refused:
            await departments.assign_to(NO_SESSION, caller, question, person.id)
        assert refused.value.status == status, (caller.login, question)
    with pytest.raises(Refused, match="requester can't be assigned"):
        await departments.assign_to(NO_SESSION, LENA, d1, SOFIA.id)
    await answers.answer(NO_SESSION, TOMAS, d1, AnswerIn(option_id="close"))
    with pytest.raises(Refused) as answered:
        await departments.assign_to(NO_SESSION, LENA, d1, KAI.id)
    assert answered.value.status == 409


async def test_reassigning_while_unanswered_moves_it(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch, FINANCE)
    d1 = qid(store, cr_id, "comp.policy.by")
    bundle = await load(NO_SESSION, store.crs[cr_id])
    never = question_out(bundle, store.questions[d1], KAI.id)
    assert (never.assigned_by, never.assigned_at) == (None, None)
    first = await departments.assign_to(NO_SESSION, LENA, d1, KAI.id)
    assert first.assigned_by is not None
    assert first.assigned_by.id == LENA.id
    out = await departments.assign_to(NO_SESSION, TOMAS, d1, BEN.id)
    assert [p.id for p in out.routed_to] == [BEN.id]
    assert out.assigned_by is not None
    assert out.assigned_by.id == TOMAS.id  # reassigning updates both
    assert first.assigned_at is not None
    assert out.assigned_at is not None
    assert out.assigned_at > first.assigned_at
    assert routes(store, cr_id)["comp.policy.by"] == ("asked", "Finance", [BEN.id])


async def test_the_requesters_person_tag_assigns_or_brings_them_in(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")  # proposed to Sofia, Finance's
    out = await departments.ask(NO_SESSION, SOFIA, d1, who(KAI))
    assert ([p.id for p in out.routed_to], store.questions[d1].assignee_id) == (
        [KAI.id],
        KAI.id,
    )
    d2 = qid(store, cr_id, "crm.deal.amendments")  # Sales Ops': Kai isn't in it
    before = routes(store, cr_id)["crm.deal.amendments"]
    await departments.ask(NO_SESSION, SOFIA, d2, who(KAI))
    assert routes(store, cr_id)["crm.deal.amendments"] == before
    event = store.events[-1]
    assert (event.type, event.data) == (
        "department_asked",
        {"question_id": d2, "person_id": str(KAI.id)},
    )
    with pytest.raises(Refused) as outsider:  # an assignee can't redirect it
        await departments.ask(NO_SESSION, KAI, d2, to(FINANCE))
    assert outsider.value.status == 403


async def test_an_assignee_who_left_the_department_or_the_project_cant_answer(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stale assignment gives no authority: moved to Sales Ops, or removed from the
    project, Kai can't answer or sign for Finance any more."""
    cr_id = await understood(monkeypatch, FINANCE)
    d1 = qid(store, cr_id, "comp.policy.by")
    await departments.assign_to(NO_SESSION, LENA, d1, KAI.id)
    at = store.people.index(KAI)
    moved = member_of("kai", "Sales Ops").model_copy(update={"id": KAI.id})
    removed = KAI.model_copy(update={"departments": [], "signs_off": []})
    for stale in (moved, removed):
        store.people[at] = stale
        with pytest.raises(Refused) as refused:
            await answers.answer(NO_SESSION, stale, d1, AnswerIn(option_id="close"))
        assert refused.value.status == 403
    store.people[at] = KAI
    assert (
        await answers.answer(NO_SESSION, KAI, d1, AnswerIn(option_id="close"))
    ).status == "confirmed"


async def test_a_proposal_stays_the_requesters_until_she_asks(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Requester-first (ADR 0010 §2): while it's proposed to Sofia, Finance's sign-off
    people can't answer or assign it, and its members don't see it read-only."""
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    bundle = await load(NO_SESSION, store.crs[cr_id])
    q = store.questions[d1]
    assert q.status == "proposed"
    assert not question_out(bundle, q, LENA.id).can_assign
    with pytest.raises(Refused) as answered:
        await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    assert answered.value.status == 403
    with pytest.raises(Refused) as assigned:
        await departments.assign_to(NO_SESSION, LENA, d1, KAI.id)
    assert assigned.value.status == 409
    assert department_cards.department_questions(bundle, KAI.id) == []
    asked = await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    assert asked.status == "asked"
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert [x.id for x in department_cards.department_questions(bundle, KAI.id)] == [d1]


async def test_the_cards_ask_assigns_only_what_a_mention_would(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once Finance has it, asking Kai from the card tags him, as a reply's mention
    would: it isn't the requester's to hand out any more."""
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    await departments.ask(NO_SESSION, SOFIA, d1, who(KAI))
    assert store.questions[d1].assignee_id is None
    event = store.events[-1]
    assert (event.type, event.data) == (
        "department_asked",
        {"question_id": d1, "person_id": str(KAI.id)},
    )
