"""Once the requester answers a premise question (LOGIQ 0.9.0), the card PROTOLAB and the
Explorer read drops the request's wrong claim about today (the understood text and
``change.from``), so the answer, in the decisions, says what changes (CR-1062)."""

from core.cr.explore_map import explorer_card
from core.cr.explore_read import PREMISE_KEY
from core.cr.tests.fixture import SOFIA, bundle, decision, event, question
from core.db.cr_rows import SlotRow

CLAIM = "The total leaves out Retained Earnings"
UNDERSTOOD = event(
    1, "finding", "agent:LOGIQ", data={"understood": "It leaves out Retained Earnings"}
)
SLOTS = [
    SlotRow(slot=s, state="filled", value=v, label="stated", confidence=0.9, sources=[])
    for s, v in (("change.from", CLAIM), ("change.to", "Add the period's profit"))
]


def _card(answered: bool) -> str:
    asked = question(9, PREMISE_KEY, None, "confirmed" if answered else "asked",
                     decision_id="D-9" if answered else None)  # fmt: skip
    held = decision("D-9", PREMISE_KEY, SOFIA.id, "CR-1042")
    b = bundle(questions=[asked], decisions={"D-9": held} if answered else {},
               events=[UNDERSTOOD])  # fmt: skip
    return explorer_card(b, SLOTS).text


def test_the_wrong_claim_leaves_the_card_once_the_premise_is_answered() -> None:
    before = _card(answered=False)
    assert CLAIM in before
    assert "It leaves out Retained Earnings" in before
    after = _card(answered=True)
    assert CLAIM not in after
    assert "It leaves out Retained Earnings" not in after
    assert "Add the period's profit" in after  # what changes stays
    assert PREMISE_KEY in after  # the answer is there instead
