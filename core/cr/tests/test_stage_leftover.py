"""The CR's stage where the old fallback said "At <Step>": each real
case has its own row, and the fallback is only the true leftover. ``test_stage`` names
the people."""

from core.cr.bundle import as_person
from core.cr.reread_limits import MAX_REREADS, REASON
from core.cr.run_state import run_of
from core.cr.stage import stage_of
from core.cr.tests.fixture import AISHA, LENA, SOFIA, event, question, run
from core.cr.tests.simulation_factory import FINGERPRINT, simulation_row
from core.cr.tests.test_stage import ADA, OPEN, RECEIVED, SETTLED, make, seen
from core.db.cr_rows import EventRow


def test_logiq_cant_tell_the_kind_of_change() -> None:
    """CR-1053: LOGIQ's reading was unsure of the change type and asked nothing, so the
    CR waits in ``needs_clarification`` with no question open."""
    unsure = make("needs_clarification", questions=[])
    sofia = stage_of(unsure, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label, sofia.agent) == (
        "understand",
        "action",
        "LOGIQ can't tell what kind of change this is",
        "LOGIQ",
    )
    assert sofia.detail == "Reply with what should change and LOGIQ reads it again"
    assert sofia.mark == "turn"
    lena = stage_of(unsure, LENA.id)
    assert (lena.state, lena.detail) == (
        "waiting",
        "Sofia can reply to say what should change",
    )
    asked_aside = question(3, "comp.note", None, "asked", blocking=False)
    waiting = make("awaiting_answers", questions=[*SETTLED, asked_aside])
    assert seen(waiting, SOFIA.id)[2] == "LOGIQ can't tell what kind of change this is"


def test_past_the_reread_limit_edit_is_the_way_on() -> None:
    """``MAX_REREADS`` re-reads since the last edit: a reply is only stored, so 9b
    offers Edit request, and an edit starts the count again."""
    reads = [
        event(10 + i, "status_changed", as_person(SOFIA.id), to_status="reopened",
              reason=REASON)
        for i in range(MAX_REREADS)
    ]  # fmt: skip
    used = make("needs_clarification", questions=[], events=[RECEIVED, *reads])
    sofia = stage_of(used, SOFIA.id)
    assert (sofia.state, sofia.label, sofia.detail) == (
        "action",
        "LOGIQ can't tell what kind of change this is",
        "LOGIQ has read it again 10 times, so replies are kept but not read",
    )
    assert sofia.action is not None
    assert (sofia.action.kind, sofia.action.primary) == ("edit", True)
    lena = stage_of(used, LENA.id)  # not hers to edit
    assert (lena.state, lena.action) == ("waiting", None)
    ada = stage_of(used, ADA.id)
    assert ada.action is not None
    assert (ada.state, ada.action.primary) == ("waiting", False)
    one_left = make("needs_clarification", questions=[], events=[RECEIVED, *reads[1:]])
    assert stage_of(one_left, SOFIA.id).detail == (
        "Reply with what should change and LOGIQ reads it again"
    )
    edited = event(30, "edited", as_person(SOFIA.id), data={})
    fresh = make("needs_clarification", questions=[], events=[RECEIVED, *reads, edited])
    assert stage_of(fresh, SOFIA.id).detail == (
        "Reply with what should change and LOGIQ reads it again"
    )


def test_edit_is_offered_while_waiting_on_answers_until_approvals() -> None:
    unplaced = make("needs_clarification", questions=[])
    unsure = stage_of(unplaced, SOFIA.id)  # her turn: needs-you groups on primary
    assert unsure.action is not None
    assert (unsure.state, unsure.action.kind, unsure.action.primary) == (
        "action",
        "edit",
        True,
    )
    admin = stage_of(unplaced, ADA.id)  # may edit, but it isn't her turn
    assert admin.action is not None
    assert (admin.state, admin.action.kind, admin.action.primary) == (
        "waiting",
        "edit",
        False,
    )
    waiting = make(questions=OPEN)
    sofia = stage_of(waiting, SOFIA.id)
    assert sofia.action is not None
    assert sofia.secondary is not None
    assert (sofia.action.label, sofia.secondary.kind) == ("See the question", "edit")
    assert stage_of(waiting, LENA.id).secondary is None
    ada = stage_of(waiting, ADA.id)
    assert ada.action is not None
    assert (ada.action.kind, ada.action.primary, ada.secondary) == ("edit", False, None)
    approved = event(5, "behaviour_approved", as_person(SOFIA.id), data={})
    locked = make(questions=OPEN, events=[RECEIVED, approved])
    assert stage_of(locked, SOFIA.id).secondary is None
    running = make(questions=OPEN, run=run(False, None))
    assert run_of(running, SOFIA.id).can_edit is False


def test_logiqs_reading_didnt_pass_its_checks() -> None:
    invalid = make("needs_clarification", questions=[], run=run(True, "schema_invalid"))
    assert seen(invalid, SOFIA.id)[:3] == (
        "understand",
        "action",
        "LOGIQ couldn't make a valid reading of the request",
    )


def test_a_question_nobody_signs_off_for() -> None:
    kept = question(1, "comp.policy.by", "Finance", "routed", routed_to=[])
    held = make(questions=[kept, SETTLED[1]])
    sofia = stage_of(held, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label, sofia.detail) == (
        "understand",
        "waiting",
        "Nobody signs off for Finance yet",
        "1 question waits until someone does",
    )
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.tab) == ("See what's waiting", "foryou")
    assert stage_of(held, LENA.id).action is None


def test_questions_the_per_person_cap_holds() -> None:
    kept = question(2, "crm.deal.amount", "Sales Ops", "routed", routed_to=[AISHA.id])
    aside = question(3, "crm.note", "Sales Ops", "asked", routed_to=[AISHA.id])
    held = make(
        questions=[SETTLED[0], kept, aside.model_copy(update={"blocking": False})]
    )
    sofia = stage_of(held, SOFIA.id)
    assert (sofia.state, sofia.label, sofia.detail, sofia.action) == (
        "waiting",
        "Questions are queued until Aisha has room",
        "At most 5 are open per person at a time",
        None,
    )
    assert stage_of(held, AISHA.id).label == "Questions are queued until you have room"


def _approved(sim_id: str = "SIM-0001") -> list[EventRow]:
    approved = event(
        5,
        "behaviour_approved",
        as_person(SOFIA.id),
        data={"fingerprint": FINGERPRINT, "simulation_id": sim_id},
    )
    return [RECEIVED, approved]


def test_approved_but_the_contract_was_replaced() -> None:
    """A signer joined in sign-off (ADR 0014 §4): the version is superseded with the
    fingerprint unchanged, so the approval stands but no contract is live. Only a
    second Approve builds the next version."""
    ready = simulation_row(guessed=[])
    replaced = event(
        6,
        "contract_superseded",
        "agent:PACTIQ@0.1.0",
        reason="Finance was brought in, so contract v1 was superseded",
        data={"version": 1},
    )
    bundle = make(
        "in_business_review",
        newest=ready,
        simulation=ready,
        events=[*_approved(), replaced],
    )
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label, sofia.detail) == (
        "approve",
        "action",
        "The behaviour needs your approval again",
        "Finance was brought in, so contract v1 was superseded",
    )
    assert sofia.since == replaced.at
    assert [s.state for s in sofia.steps] == ["done", "done", "current", "ahead"]
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.at, sofia.action.primary) == (
        "Approve the behaviour",
        "approve",
        True,
    )
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.label) == (
        "waiting",
        "Waiting on Sofia to approve the behaviour again",
    )


def test_awaiting_approvals_with_no_contract_built() -> None:
    """An approval from before Approve built contracts: ``approval.approve`` builds
    one in ``awaiting_approvals`` too."""
    ready = simulation_row(guessed=[])
    bundle = make(
        "awaiting_approvals", newest=ready, simulation=ready, events=_approved()
    )
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.step, sofia.label, sofia.detail) == (
        "approve",
        "The behaviour needs your approval again",
        "No contract was built from your approval",
    )


def test_the_floor_names_nothing_waiting() -> None:
    odd = question(1, "comp.policy.by", "Finance", "answered")
    floor = make("in_business_review", questions=[odd, SETTLED[1]])
    assert seen(floor, SOFIA.id) == (
        "understand",
        "waiting",
        "Nothing is waiting on anyone at Understand",
        None,
    )
