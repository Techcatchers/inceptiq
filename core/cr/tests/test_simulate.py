"""Simulate over the synthetic seed (ADR 0004 §6): readings A-D to the cent, the approved
behaviour, an old option's stored consequence, and threshold what-ifs on the boundary
examples."""

import uuid
from datetime import UTC, datetime

import pytest

from core.agents.logiq.schemas import ClarifierOutput
from core.agents.logiq.tests.cr1042 import REPLY
from core.cr import asking, pricing, simulate
from core.cr.question_view import option_out
from core.cr.simulate import RunIn
from core.cr.tests.fixture import CR, DECISIONS, OPTIONS, QUESTIONS, SOFIA, bundle
from core.db.cr_rows import ExampleRow
from core.engine.schemas import Rules
from synthetic import cr1042

ROWS = [
    ExampleRow.model_validate(e | {"project_id": str(uuid.uuid4())})
    for e in cr1042.examples()
]
APPROVED = {
    "policy_by": "close",
    "amount": "amended",
    "credits": "applied_and_tagged",
    "threshold": "accelerator",
}


def test_readings_a_to_d_from_the_seed_with_their_difference_from_today() -> None:
    today = simulate.as_is(ROWS)
    assert today is not None
    assert today.policy_by == "booking"  # reading D: what the systems pay now
    at = datetime(2026, 11, 13, 10, 31, tzinfo=UTC)
    out = [simulate.example_out(row, today, at) for row in ROWS]
    assert {e.computed_at for e in out} == {at}
    paid = {
        r.id: (r.payout.payout_cents, r.delta_cents, r.as_is)
        for e in out
        for r in e.readings
    }
    assert paid == {
        "A": (2_400_000, 600_000, False),
        "B": (1_800_000, 0, False),
        "C": (2_000_000, -400_000, False),  # DL-4502 at booking pays v2's 8% today
        "D": (1_800_000, 0, True),
    }
    plain = simulate.example_out(ROWS[0], None, at)
    assert {r.delta_cents for r in plain.readings} == {None}


def test_the_boundary_examples_follow_the_thresholds() -> None:
    accelerate = Rules.model_validate(APPROVED)
    at_110 = accelerate.model_copy(update={"threshold_bp": 11_000})
    results = simulate.run(
        ROWS,
        [
            RunIn(example_id="BD-100", rules=accelerate),
            RunIn(example_id="BD-101", rules=accelerate),
            RunIn(example_id="BD-101", rules=at_110),
        ],
    )
    assert [r.payout.payout_cents for r in results] == [2_000_000, 2_030_000, 2_020_000]
    exception = simulate.run(ROWS, [RunIn(example_id="EX-1", rules=accelerate)])[0]
    assert exception.payout.flags == ["credits_exceed_amount"]
    with pytest.raises(simulate.UnknownExampleError):
        simulate.run(ROWS, [RunIn(example_id="DL-0000", rules=accelerate)])


def test_nothing_is_priced_at_ask_time_and_an_old_option_still_reads() -> None:
    """LOGIQ 0.10.0's options set no engine rule, so the engine prices none; an option
    stored before that keeps its rule and its consequence, read as stored."""
    first = ClarifierOutput.model_validate(REPLY).ambiguities[0]
    stored = asking.draft(first).options
    assert stored == [
        {
            "id": "close",
            "text": "The close date",
            "detail": None,
            "rules": None,
            "consequence": None,
        },
        {
            "id": "booking",
            "text": "The booking date",
            "detail": None,
            "rules": None,
            "consequence": None,
        },
    ]
    assert pricing.money(stored) == 0
    assert pricing.money(OPTIONS) == 600_000
    old = option_out(OPTIONS[0], None)
    assert old.consequence is not None
    assert old.consequence.payout_cents == 2_400_000


def test_the_approved_behaviour_pays_18000() -> None:
    rules = {
        "Q-1042-01": {"policy_by": "close"},
        "Q-1042-02": {"amount": "amended"},
        "Q-1042-03": {"credits": "applied_and_tagged"},
        "Q-1042-04": {"threshold": "accelerator"},
    }
    settled = [
        q.model_copy(update={"status": "confirmed", "decision_id": f"D-{q.seq}"})
        for q in QUESTIONS
    ]
    made = {
        f"D-{q.seq}": DECISIONS["D-0143"].model_copy(
            update={"id": f"D-{q.seq}", "rules": rules[q.id]}
        )
        for q in QUESTIONS
    }
    ready = bundle(
        cr=CR.model_copy(update={"status": "ready_to_explore"}),
        questions=settled,
        decisions=made,
        examples=ROWS,
    )
    found = simulate.behaviour(ready)
    assert found is not None
    assert found.payout is not None
    assert (found.example_id, found.payout.payout_cents) == ("DL-4471", 1_800_000)
    assert found.reading_id == "B"  # same policy, basis and rate; D only pays alike
    assert found.payout.flags == ["amended_after_close"]
    assert found.unpriced == []
    assert [line.label for line in found.decisions] == ["D1", "D2", "D3", "D4"]
    assert found.approval is not None
    assert found.approval.by.id == SOFIA.id
    assert simulate.behaviour(bundle(examples=ROWS)) is None  # D2 is still open
    assert simulate.behaviour(bundle(examples=[])) is None


def test_an_other_answer_leaves_the_behaviour_unpriced() -> None:
    settled = [
        q.model_copy(update={"status": "confirmed", "decision_id": f"D-{q.seq}"})
        for q in QUESTIONS
    ]
    made = {
        f"D-{q.seq}": DECISIONS["D-0143"].model_copy(
            update={
                "id": f"D-{q.seq}",
                "rules": None if q.seq == 4 else {"policy_by": "close"},
            }
        )
        for q in QUESTIONS
    }
    found = simulate.behaviour(bundle(questions=settled, decisions=made, examples=ROWS))
    assert found is not None
    assert (found.unpriced, found.payout, found.reading_id) == (["D4"], None, None)


def test_a_disputed_decision_is_left_out_of_the_behaviour() -> None:
    settled = [
        q.model_copy(update={"status": "confirmed", "decision_id": f"D-{q.seq}"})
        for q in QUESTIONS
    ]
    made = {
        f"D-{q.seq}": DECISIONS["D-0143"].model_copy(
            update={
                "id": f"D-{q.seq}",
                "rules": {"amount": "amended"},
                "status": "disputed" if q.seq == 2 else "confirmed",
            }
        )
        for q in QUESTIONS
    }
    found = simulate.behaviour(bundle(questions=settled, decisions=made, examples=ROWS))
    assert found is not None
    assert [line.label for line in found.decisions] == ["D1", "D3", "D4"]
