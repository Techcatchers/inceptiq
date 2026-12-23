"""The CR's read models over an in-memory CR-1042 (ADR 0004 §7): For you per person,
the header, and each tab. No database."""

import uuid
from collections.abc import Sequence

from pydantic import JsonValue

from core.cr import department_cards, expense, tabs, views
from core.cr.areas import Picked
from core.cr.bundle import as_person, evidence, open_answers, reporting_fact
from core.cr.for_you import (
    AnsweredCard,
    ApproveBehaviourCard,
    DecidedCard,
    DepartmentCard,
    QuestionCard,
    RiskCard,
    WaitingCard,
)
from core.cr.tests.fixture import (
    AISHA,
    ANSWERS,
    CR,
    DEPTS,
    EVENTS,
    KENJI,
    LENA,
    PEOPLE,
    QUESTIONS,
    SOFIA,
    TOMAS,
    bundle,
    dept,
    event,
    member_of,
    question,
    run,
)
from core.db.rows import Member


def kinds(cards: Sequence[object]) -> list[str]:
    return [str(getattr(card, "kind", "")) for card in cards]


def first[T](cards: Sequence[object], kind: type[T]) -> T:
    return next(card for card in cards if isinstance(card, kind))


def test_aisha_sees_her_question_first() -> None:
    mine = views.for_you(bundle(), AISHA.id)
    assert mine.acting_as == "Sales Ops"
    assert kinds(mine.cards) == ["question"]
    question = first(mine.cards, QuestionCard).question
    assert question.label == "D2"
    consequence = question.options[0].consequence
    assert consequence is not None
    assert consequence.payout_cents == 2_400_000


def test_lena_sees_what_she_answered() -> None:
    mine = views.for_you(bundle(), LENA.id)
    assert kinds(mine.cards) == ["answered"]
    answered = first(mine.cards, AnsweredCard).question
    assert answered.my_answer is not None
    assert answered.my_answer.option_id == "close"
    assert answered.decision is not None
    assert answered.decision.by is not None
    assert answered.decision.by.display_name == "Lena"


def test_the_owner_sees_what_blocks_and_who_to_assign() -> None:
    mine = views.for_you(bundle(run=run(True, "error")), SOFIA.id)
    assert mine.acting_as == "requirement owner"
    assert kinds(mine.cards) == ["run_failed", "no_sign_off", "waiting", "risk"]
    waiting = first(mine.cards, WaitingCard)
    assert (waiting.answered, waiting.total) == (2, 4)
    risk = first(mine.cards, RiskCard)
    assert risk.reason == "Commission expense affects financial reporting"


def test_a_floor_matching_no_department_shows_no_card() -> None:
    """With no department of the project to match, the requester is the fallback, as
    for a question: nothing to tell them on For you."""
    unmatched = bundle(areas={"risk.financial_reporting": Picked(None, "none")})
    assert "unmatched_floor" not in kinds(views.for_you(unmatched, SOFIA.id).cards)


def test_a_member_who_doesnt_sign_off_sees_the_department_read_only() -> None:
    """ADR 0014 §3: Kai is in Finance without signing off: a department card and a
    read-only inbox row, until a sign-off person assigns him."""
    kai = member_of("kai", "Finance")
    asked = question(5, "comp.cap", "Finance", "asked", routed_to=[LENA.id])
    found = bundle(
        people={**PEOPLE, kai.id: kai},
        questions=[*QUESTIONS, asked],
    )
    card = first(views.for_you(found, kai.id).cards, DepartmentCard)
    assert (card.department.name, card.question_labels, card.assignee) == (
        "Finance",
        ["D5"],
        None,
    )
    assert [q.id for q in department_cards.department_questions(found, kai.id)] == [
        asked.id
    ]
    assert department_cards.department_questions(found, LENA.id) == []  # she signs off
    item = views.inbox_item(found, asked, kai.id, can_answer=False)
    assert (item.can_answer, item.question.can_assign) == (False, False)
    assert views.inbox_item(found, asked, LENA.id).question.can_assign


def test_business_review_offers_the_behaviour() -> None:
    """ADR 0007 §1: the CR rests in business review; ready to explore no longer offers it."""
    early = bundle(cr=CR.model_copy(update={"status": "ready_to_explore"}))
    cards = views.for_you(early, SOFIA.id).cards
    assert not any(isinstance(c, ApproveBehaviourCard) for c in cards)
    ready = bundle(cr=CR.model_copy(update={"status": "in_business_review"}))
    approve = first(views.for_you(ready, SOFIA.id).cards, ApproveBehaviourCard)
    assert approve.example_id == "DL-4471"
    assert approve.approval is not None


def test_what_to_do_comes_before_what_was_answered() -> None:
    """The user, 17 Nov: the owner's Approve sits above the questions they answered."""
    answer = ANSWERS["Q-1042-01"][0].model_copy(update={"person_id": SOFIA.id})
    ready = bundle(
        cr=CR.model_copy(update={"status": "in_business_review"}),
        answers={"Q-1042-01": [answer]},
    )
    got = kinds(views.for_you(ready, SOFIA.id).cards)
    assert got.index("approve_behaviour") < got.index("answered")
    assert got[-1] == "answered"


def test_involved_is_the_people_tab_less_the_requester() -> None:
    """Requests' Involved list: a routed person and a department member are in, with
    who raised it and its departments; the requester (her own list) and someone in no
    involved department are not."""
    b = bundle()
    row = views.involved_summary(b, AISHA.id)
    assert row is not None
    assert row.raised_by is not None
    assert row.raised_by.id == SOFIA.id
    assert "Finance" in [d.name for d in row.departments]
    assert views.involved_summary(b, TOMAS.id) is not None
    assert views.involved_summary(b, SOFIA.id) is None
    assert views.involved_summary(b, KENJI.id) is None


def test_an_onlooker_sees_whats_decided() -> None:
    mine = views.for_you(bundle(), KENJI.id)
    assert mine.acting_as is None
    assert kinds(mine.cards) == ["decided", "decided"]
    reused = [c for c in mine.cards if isinstance(c, DecidedCard)][1].decision
    assert (reused.id, reused.reused_from, reused.by) == ("D-0142", "CR-0991", None)
    assert kinds(views.for_you(bundle(questions=[]), KENJI.id).cards) == ["nothing"]


def test_the_header() -> None:
    out = views.cr_out(bundle(run=run(False, None)), AISHA.id)
    assert (out.run.state, out.counts.needs_you, out.counts.answered) == (
        "running",
        1,
        2,
    )
    assert out.risk is not None
    assert (out.risk.level, out.risk.label) == (4, "High")
    assert out.behaviour_approval is not None
    moved = bundle(cr=CR.model_copy(update={"fingerprint": "e" * 64}))
    assert views.cr_out(moved, SOFIA.id).behaviour_approval is None
    assert views.cr_out(bundle(run=None), SOFIA.id).run.state == "idle"
    assert views.summary(bundle(risk=None), SOFIA.id).risk is None


def test_the_inbox_and_the_evidence() -> None:
    whole = bundle()
    assert [q.id for q in views.waiting_on(whole, AISHA.id)] == ["Q-1042-02"]
    item = views.inbox_item(whole, whole.questions[1], AISHA.id)
    assert (item.cr_id, item.raised_by.display_name) == ("CR-1042", "Sofia")
    assert open_answers(whole) == 2
    risk = evidence(whole)
    assert (risk.change_type, risk.financial_reporting.value) == ("logic_change", True)
    legacy = CR.model_copy(  # stored before LOGIQ 0.10.0 renamed the fact
        update={"facts": {"commission_expense": {"value": True, "quote": "Pay 8%"}}}
    )
    assert evidence(bundle(cr=legacy)).financial_reporting.value
    assert reporting_fact(legacy.facts) == {"value": True, "quote": "Pay 8%"}


def test_conversation_folds_answers_and_keeps_the_request() -> None:
    entries = tabs.conversation(bundle(), SOFIA.id)
    assert entries[0].text == CR.text
    assert entries[0].actor.role == "requirement owner"
    finding = entries[1]
    assert (finding.actor.name, finding.status) == ("LOGIQ", "needs_clarification")
    assert [q.label for q in finding.questions] == ["D1", "D2"]
    assert finding.slots[0].value == "8%"
    assert [a.label for a in entries[2].answers] == ["D1", "D2"]
    assert entries[-1].text == "Also Q3"


def test_people_risk_and_timeline() -> None:
    people = tabs.people(bundle())
    assert people[0].person is not None
    assert people[0].person.id == SOFIA.id
    finance = [p for p in people if p.department and p.department.name == "Finance"]
    assert TOMAS.id in {
        p.person.id for p in finance if p.person
    }  # signs off for Finance
    assert all(p.signs for p in finance)
    risk = tabs.risk(bundle())
    assert risk is not None
    assert (risk.score, risk.unmeasured) == (15, ["money", "people"])
    assert tabs.risk(bundle(risk=None)) is None
    timeline = tabs.timeline(bundle())
    assert timeline[0].type == "message"
    assert timeline[-1].to_status == "received"


def test_a_mention_never_takes_the_focus_and_ends_at_approval() -> None:
    """ADR 0010 §2: the latest mention per department that asked nothing, after the
    holder's questions, until the CR is approved for dev."""
    sales = str(DEPTS["Sales Ops"].id)
    mention: list[JsonValue] = [{"department_id": sales, "asked": []}]
    said = [
        event(
            20 + n,
            "message",
            as_person(SOFIA.id),
            data={"text": text, "mentions": mention},
        )
        for n, text in enumerate(("First", "Latest"))
    ]
    mentioned = bundle(events=[*EVENTS, *said])
    cards = views.for_you(mentioned, AISHA.id).cards
    assert kinds(cards) == ["question", "mentioned"]
    assert getattr(cards[1], "text", None) == "Latest"
    assert kinds(views.for_you(mentioned, LENA.id).cards) == ["answered"]
    done = bundle(
        events=[*EVENTS, *said],
        cr=CR.model_copy(update={"status": "approved_for_dev"}),
    )
    assert "mentioned" not in kinds(views.for_you(done, AISHA.id).cards)


def test_finances_expense_card_follows_the_reporting_area() -> None:
    """The requester always; a member of the department financial reporting matched;
    with none matched, only the requester. App roles never count."""
    kai = member_of("kai", "Finance")  # a member who doesn't sign off still sees it
    people = {**bundle().people, kai.id: kai}
    matched = bundle(
        people=people,
        areas={"risk.financial_reporting": Picked(dept("Finance"), "department")},
    )
    assert [expense.visible_to(matched, p.id) for p in (SOFIA, LENA, kai, AISHA)] == [
        True,
        True,
        True,
        False,
    ]
    for verdict in ("none", "ambiguous", "unknown"):
        nothing = bundle(
            people=people, areas={"risk.financial_reporting": Picked(None, verdict)}
        )
        assert [expense.visible_to(nothing, p.id) for p in (SOFIA, LENA)] == [
            True,
            False,
        ]


def test_a_stale_assignee_is_offered_nothing_and_finance_holds_it_again() -> None:
    """Kai was assigned Finance's question: while he's in Finance it's his alone; moved
    to Sales Ops, or removed from the project, he's offered nothing (as the answer
    route refuses him), and Finance's sign-off people see it again (M1)."""
    kai = member_of("kai", "Finance")
    held = question(9, "comp.cap", "Finance", "asked", routed_to=[kai.id])
    held = held.model_copy(update={"assignee_id": kai.id})
    moved = kai.model_copy(update={"departments": [DEPTS["Sales Ops"].id]})

    def offered(people: dict[uuid.UUID, Member], caller: uuid.UUID) -> list[str]:
        found = bundle(people=people, questions=[*QUESTIONS, held])
        return [q.id for q in views.waiting_on(found, caller) if q.id == held.id]

    assert offered({**PEOPLE, kai.id: kai}, kai.id) == [held.id]
    assert offered({**PEOPLE, kai.id: kai}, LENA.id) == []  # Kai has it
    for stale in ({**PEOPLE, kai.id: moved}, dict(PEOPLE)):
        assert offered(stale, kai.id) == []
        assert offered(stale, LENA.id) == [held.id]
    moved_bundle = bundle(people={**PEOPLE, kai.id: moved}, questions=[held])
    assert department_cards.department_questions(moved_bundle, kai.id) == []
