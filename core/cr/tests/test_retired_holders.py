"""ADR 0017 §5: a CR holding a decision an admin retired is unchanged (its fingerprint,
behaviour and contract capture read it as before), its card gains the quiet note, and
a new question on the key is asked again."""

from datetime import timedelta

from core.cr import simulate
from core.cr.contract_build import capture
from core.cr.loop import current_fingerprint
from core.cr.question_view import decision_out
from core.cr.tests.fixture import AT, DECISIONS, LENA, QUESTIONS, bundle
from core.cr.tests.test_simulate import ROWS
from core.db.cr_rows import DecisionEventRow
from core.risk.routing import Known, reuse

SETTLED = [q.model_copy(update={"status": "confirmed"}) for q in QUESTIONS]
"""Every question settled, so the behaviour runs."""
EVENT = DecisionEventRow(
    id=1,
    decision_id="D-0142",
    type="retired",
    actor=LENA.id,
    reason="Finance is rewriting the credit policy",
    data={"superseded_by": "D-0184"},
    at=AT + timedelta(days=6),
)


def _retired() -> dict[str, object]:
    held = DECISIONS["D-0142"].model_copy(
        update={"status": "retired", "superseded_by": "D-0184"}
    )
    return {
        "questions": SETTLED,
        "examples": ROWS,
        "decisions": DECISIONS | {"D-0142": held},
        "retired": {"D-0142": EVENT},
    }


def test_a_holder_keeps_its_fingerprint_behaviour_and_capture() -> None:
    before, after = bundle(questions=SETTLED, examples=ROWS), bundle(**_retired())
    assert current_fingerprint(after) == current_fingerprint(before)
    was, now = simulate.behaviour(before), simulate.behaviour(after)
    assert was is not None
    assert now is not None
    assert (now.rules, now.payout, now.unpriced) == (
        was.rules,
        was.payout,
        was.unpriced,
    )
    assert [d.label for d in now.decisions] == [d.label for d in was.decisions]
    old, new = capture(before, [], {}), capture(after, [], {})
    assert [(c.id, c.value) for c in new] == [(c.id, c.value) for c in old]
    assert {c.id: c.status for c in new}["D-0142"] == "retired"  # recorded as it is


def test_the_card_notes_the_retire_and_only_a_retired_one() -> None:
    held = bundle(**_retired())
    note = decision_out(held, held.decisions["D-0142"]).retired
    assert note is not None
    assert (note.at, note.superseded_by) == (EVENT.at, "D-0184")
    assert decision_out(held, held.decisions["D-0143"]).retired is None
    stale = bundle(retired={"D-0143": EVENT})  # an event, but not retired now
    assert decision_out(stale, stale.decisions["D-0143"]).retired is None


def test_a_new_question_on_a_retired_key_is_asked_again() -> None:
    known = [
        Known(
            id="D-0142",
            key="finance.credits.reduce_basis",
            scope={},
            status="retired",
            valid_until=None,
        )
    ]
    verdict, match = reuse("finance.credits.reduce_basis", {}, known, AT)
    assert verdict == "asked_again"
    assert match is not None
