"""The header's run after ADR 0008 §6: cancelled with who and when, the elapsed start
kept, the edit lock from the first approval, and who may stop, edit or run again."""

from core.cr.bundle import as_person
from core.cr.run_state import CANCELLED, edit_locked_at, run_of
from core.cr.tests.fixture import AT, LENA, PEOPLE, SOFIA, bundle, event, person, run
from core.db.cr_rows import AgentRunRow

ADA = person("ada").model_copy(update={"app_role": "admin"})
PEOPLE_AND_ADA = {**PEOPLE, ADA.id: ADA}
CANCEL = event(90, "run_cancelled", as_person(SOFIA.id), reason="Cancelled by Sofia")
EDIT = event(91, "edited", as_person(ADA.id), data={"from": "a", "to": "b"})


def _cancelled() -> AgentRunRow:
    return run(True, "error").model_copy(update={"error_kind": CANCELLED})


def test_a_running_stage_may_be_stopped_by_the_owner_or_an_admin_only() -> None:
    found = bundle(run=run(False, None), people=PEOPLE_AND_ADA)
    assert [run_of(found, p).can_cancel for p in (SOFIA.id, ADA.id, LENA.id)] == [
        True,
        True,
        False,
    ]
    assert run_of(found).can_cancel is False  # no caller
    out = run_of(found, SOFIA.id)
    assert (out.state, out.started_at, out.can_edit, out.can_run_again) == (
        "running",
        AT,
        False,
        False,
    )


def test_a_cancelled_run_says_who_and_when_and_may_be_edited_or_run_again() -> None:
    found = bundle(run=_cancelled(), events=[CANCEL, EDIT], people=PEOPLE_AND_ADA)
    out = run_of(found, ADA.id)
    assert (out.state, out.error_kind, out.started_at) == ("cancelled", CANCELLED, AT)
    assert out.cancelled is not None
    assert (out.cancelled.by.id, out.cancelled.at) == (SOFIA.id, CANCEL.at)
    assert out.edited is not None
    assert out.edited.by.id == ADA.id
    assert (out.can_cancel, out.can_edit, out.can_run_again) == (False, True, True)
    assert run_of(found, LENA.id).can_run_again is False


def test_a_failed_run_may_be_edited_but_offers_retry_not_run_again() -> None:
    out = run_of(bundle(run=run(True, "error"), events=[]), SOFIA.id)
    assert (out.state, out.cancelled, out.started_at) == ("failed", None, None)
    assert (out.can_edit, out.can_run_again) == (True, False)


def test_approvals_lock_the_text_for_good_but_not_running_it_again() -> None:
    approved = event(80, "behaviour_approved", as_person(SOFIA.id))
    to_approvals = event(
        70, "status_changed", "agent:PACTIQ@0.1.0", to_status="awaiting_approvals"
    )
    assert edit_locked_at([approved, to_approvals]) == to_approvals.at  # the first
    assert edit_locked_at([CANCEL]) is None
    found = bundle(run=_cancelled(), events=[approved, CANCEL])
    out = run_of(found, SOFIA.id)
    assert out.edit_locked_at == approved.at
    assert (out.can_edit, out.can_run_again) == (False, True)
