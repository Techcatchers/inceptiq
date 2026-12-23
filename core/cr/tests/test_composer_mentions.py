"""The composer's @mentions, without a database: the body dedupes,
a mentioned person is tagged, may answer only a department question routed to them
while in its department, falls back to its sign-off people once they leave, and has a
"mentioned you" card while no question went to them."""

import uuid

# views loads cold only after expense: an existing import cycle
import core.cr.expense  # noqa: F401  # pyright: ignore[reportUnusedImport]
from core.cr import department_cards, involved, views
from core.cr.bundle import Bundle, answers_for, ref
from core.cr.for_you import MentionedCard, QuestionCard
from core.cr.schemas import CrIn
from core.cr.tests.fixture import CR, LENA, SOFIA, bundle, member_of, question
from core.db.cr_rows import QuestionRow
from core.db.rows import Member

KAI = member_of("kai", "Finance")
RAJ = member_of("raj", "Sales Ops")
MENTIONED = CR.model_copy(update={"auto_route_people": [KAI.id, RAJ.id]})


def world(questions: list[QuestionRow], kai: Member = KAI) -> Bundle:
    people = {p.id: p for p in (SOFIA, LENA, kai, RAJ)}
    return bundle(
        cr=MENTIONED, people=people, questions=questions, answers={}, decisions={}
    )


def test_the_body_dedupes_the_people() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    assert CrIn(text="Pay 8%", auto_route_people=[a, a, b]).auto_route_people == [a, b]


def test_a_person_mentioned_at_creation_is_tagged_first() -> None:
    cr = CR.model_copy(update={"auto_route_people": [KAI.id]})
    assert involved.tagged(bundle(cr=cr)) == [KAI.id]
    assert involved.tagged(bundle()) == []


def test_a_mentioned_person_answers_only_what_is_routed_to_them_in_its_department() -> (
    None
):
    theirs = question(1, "comp.x", "Finance", "asked", routed_to=[KAI.id, RAJ.id])
    later = world([theirs])
    assert answers_for(later, theirs, KAI.id)
    assert not answers_for(later, theirs, RAJ.id)  # not in Finance
    assert answers_for(later, theirs, LENA.id)  # Finance signs off, as before
    unmentioned = bundle(people=later.people, questions=[theirs])
    assert not answers_for(unmentioned, theirs, KAI.id)
    lenas = question(2, "comp.y", "Finance", "asked", routed_to=[LENA.id])
    proposed = question(3, "comp.z", "Finance", "proposed", routed_to=[SOFIA.id])
    others = world([lenas, proposed])
    assert not answers_for(others, lenas, KAI.id)  # routed to Lena, not to Kai
    assert not answers_for(others, proposed, KAI.id)  # still waits on the owner


def test_a_mentioned_route_whose_people_left_goes_back_to_the_sign_off_people() -> None:
    theirs = question(1, "comp.x", "Finance", "asked", routed_to=[KAI.id])
    lenas = views.for_you(world([theirs]), LENA.id).cards
    assert not any(isinstance(c, QuestionCard) for c in lenas)  # Kai holds it
    left = world([theirs], kai=KAI.model_copy(update={"departments": []}))
    cards = views.for_you(left, LENA.id).cards
    assert [c.question.id for c in cards if isinstance(c, QuestionCard)] == [theirs.id]
    assert not answers_for(left, theirs, KAI.id)


def test_a_mentioned_person_with_no_question_has_a_mentioned_card() -> None:
    (card,) = department_cards.mine_mentions(world([]), KAI.id)
    assert (card.by.id, card.person, card.text, card.at) == (
        SOFIA.id,
        ref(world([]), KAI.id),
        CR.text,
        CR.created_at,
    )
    shown = views.for_you(world([]), KAI.id).cards
    assert [c for c in shown if isinstance(c, MentionedCard)] == [card]
    asked = question(1, "comp.x", "Finance", "asked", routed_to=[KAI.id])
    assert department_cards.mine_mentions(world([asked]), KAI.id) == []
