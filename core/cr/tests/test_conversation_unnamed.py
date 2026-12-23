"""A question no event names (an exploration before it named its questions: CR-1060's
D5, 23 Nov) still shows in the Conversation, on the entry it was asked in, so the flow's
decision tags can open it."""

from datetime import timedelta

from core.cr import tabs
from core.cr.bundle import LOGIQ, as_person
from core.cr.tests.fixture import SOFIA, bundle, event, question

EXPLORED = event(3, "explored", LOGIQ, data={"text": "I explored 1 repo of 1"})
ANSWERED = event(
    5,
    "message",
    as_person(SOFIA.id),
    data={"answer": {"text": "Keep it", "label": "D1"}},
)


def test_an_unnamed_question_lands_on_the_entry_it_was_asked_in() -> None:
    asked = question(
        1,
        "rules.default",
        None,
        "confirmed",
        asked_at=EXPLORED.at + timedelta(seconds=1),
    )
    named = question(2, "rules.other", None, "asked", asked_at=EXPLORED.at)
    told = event(4, "status_changed", LOGIQ, to_status="awaiting_answers", reason="asks",
                 data={"question_ids": [named.id]})  # fmt: skip
    b = bundle(questions=[asked, named], events=[EXPLORED, told, ANSWERED])
    entries = tabs.conversation(b, SOFIA.id)
    shown = {e.id: [q.id for q in e.questions] for e in entries}
    assert shown[EXPLORED.id] == [
        asked.id
    ]  # unnamed: the newest entry before its asking
    assert shown[told.id] == [named.id]  # named: where its event says, and only there
    assert sum(len(v) for v in shown.values()) == 2  # each question once


def test_an_assign_that_names_it_never_hides_it() -> None:
    """An assign or a reminder names a question but isn't shown: it still lands."""
    asked = question(1, "rules.default", None, "asked", asked_at=EXPLORED.at)
    assigned = event(4, "question_assigned", LOGIQ, data={"question_id": asked.id})
    b = bundle(questions=[asked], events=[EXPLORED, assigned])
    entries = tabs.conversation(b, SOFIA.id)
    assert [q.id for e in entries for q in e.questions] == [asked.id]
