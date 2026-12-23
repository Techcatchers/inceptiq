"""The re-read's pure parts (ADR 0008 §1): the Explorer reads only the replies LOGIQ's
latest reading read, never text the card wasn't made from."""

from core.cr.bundle import LOGIQ, as_person
from core.cr.explore_map import explorer_card
from core.cr.reread import read_through
from core.cr.tests.fixture import CR, bundle, event

OWNER = as_person(CR.owner_id)


def _said(eid: int, text: str, actor: str = OWNER) -> object:
    return event(eid, "message", actor, data={"text": text})


def test_the_explorer_reads_only_the_replies_the_card_was_made_from() -> None:
    events = [
        _said(1, "Use the close date."),
        _said(2, "Someone else's view.", as_person(CR.org_id)),
        event(3, "finding", LOGIQ, data={"text": "…", "read_through": 1}),
        _said(4, "Typed while LOGIQ read."),
    ]
    found = bundle(events=events, questions=[])
    assert read_through(found.events) == 1
    assert [r.text for r in explorer_card(found, []).replies] == ["Use the close date."]


def test_before_any_reading_of_a_reply_the_explorer_reads_none() -> None:
    old = event(1, "finding", LOGIQ, data={"text": "…"})  # stored before ADR 0008
    found = bundle(events=[old, _said(2, "Late.")], questions=[])
    assert read_through(found.events) == 0
    assert explorer_card(found, []).replies == ()
