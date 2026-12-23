"""The CR's stage, rows 10 to 19: PROTOLAB, the
owner's approval and the contract, per person (``test_stage`` names them)."""

from core.cr.bundle import Bundle, as_person
from core.cr.run_state import run_of
from core.cr.stage import stage_of
from core.cr.tests.fixture import CR, LENA, SOFIA, event, question
from core.cr.tests.simulation_factory import signed_event, simulation_row
from core.cr.tests.test_explore_units import REPO
from core.cr.tests.test_link_snapshot import note, stored, with_two
from core.cr.tests.test_stage import (
    FINANCE,
    NOBODY,
    RECEIVED,
    SETTLED,
    contract,
    make,
    seen,
)
from core.cr.tests.test_unheld_views import SIM as UNHELD
from core.db.cr_rows import EventRow, ExampleRow, NewEvent


def _stored(new: NewEvent, eid: int) -> EventRow:
    return event(eid, new.type, new.actor, reason=new.reason, data=new.data)


def _sim(**changes: object) -> Bundle:
    """In business review, all answered: what PROTOLAB simulates."""
    return make("in_business_review", **changes)  # pyright: ignore[reportArgumentType]


def test_row_10_protolab_running_and_again_after_a_keep() -> None:
    running = simulation_row(outcome=None, ended_at=None)
    assert seen(_sim(newest=running), NOBODY.id) == (
        "simulate",
        "running",
        "PROTOLAB is simulating",
        None,
    )
    first = stage_of(_sim(newest=running), SOFIA.id)
    assert (first.since, first.detail) == (running.started_at, "2 runs in the sandbox")
    again_at_fp = stage_of(_sim(newest=running, simulation=simulation_row()), SOFIA.id)
    assert again_at_fp.detail is not None
    assert again_at_fp.detail.startswith("2 runs in the sandbox, on 3 scenarios of ")
    queued = stage_of(_sim(), SOFIA.id)  # due: no run yet at this fingerprint
    assert (queued.state, queued.since) == ("running", None)
    kept = ExampleRow(
        id="kept:CR-1042:x", project_id=CR.project_id, kind="kept", title="Big deal",
        inputs={}, readings=[], exercises=[], source="sim", cr_id="CR-1042",
    )  # fmt: skip
    keep = event(9, "record_kept", as_person(LENA.id), data={"example_id": kept.id})
    again = _sim(newest=running, examples=[kept], events=[RECEIVED, keep])
    assert (
        stage_of(again, SOFIA.id).label
        == "PROTOLAB is running again: “Big deal” was added"
    )


def test_row_11_protolab_failed() -> None:
    failed = simulation_row(outcome="error", error_kind="runs_failed")
    bundle = _sim(newest=failed, simulation=simulation_row())
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.detail) == (
        "failed",
        "None of PROTOLAB's runs finished · the last results stay on Simulate",
    )
    assert sofia.action is not None
    assert (sofia.action.kind, sofia.action.primary) == ("retry", True)
    assert seen(bundle, LENA.id)[3] == "View simulation"  # involved: asked D1
    assert seen(bundle, NOBODY.id)[3] is None
    # the last one finished but didn't hold: there are no results to stay (CR-1061)
    after_unheld = _sim(newest=failed, simulation=UNHELD)
    assert stage_of(after_unheld, SOFIA.id).detail == "None of PROTOLAB's runs finished"


def test_try_again_shows_protolab_simulating_before_the_worker_opens_its_row() -> None:
    """Try again's 202 queues the job; until the worker opens its row, the newest run is
    still the failed one, and the stage reads the queue instead (CR-1061, 23 Nov)."""
    failed = simulation_row(outcome="error", error_kind="runs_failed")
    queued = _sim(newest=failed, simulation_queued=True)
    sofia = stage_of(queued, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label) == (
        "simulate",
        "running",
        "PROTOLAB is simulating",
    )
    assert sofia.action is None  # no Try again while it's queued


def test_row_11_after_archive_stopped_protolab() -> None:
    stopped = simulation_row(outcome="error", error_kind="cancelled")
    archived = event(
        9, "archived", as_person(SOFIA.id), data={"simulation_id": stopped.id}
    )
    back = event(10, "unarchived", as_person(SOFIA.id))
    bundle = _sim(newest=stopped, events=[RECEIVED, archived, back])
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.detail) == (
        "failed",
        "It stopped when you archived this",
    )
    assert sofia.action is not None
    assert sofia.action.label == "Try again"
    assert stage_of(bundle, LENA.id).detail == (
        "It stopped when Sofia archived this · Sofia can run it again"
    )


def test_row_12_no_logic() -> None:
    bundle = _sim(newest=simulation_row(outcome="no_logic"))
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.agent, sofia.label) == (
        "action",
        "PROTOLAB",
        "PROTOLAB found no logic for this request",
    )
    assert sofia.action is not None
    assert (sofia.action.at, sofia.action.primary) == ("nologic", True)
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.detail) == ("waiting", "Sofia decides what to connect")
    assert lena.action is not None
    assert lena.action.label == "View simulation"
    assert seen(bundle, NOBODY.id)[3] is None


def test_row_12_when_nothing_in_the_code_linked() -> None:
    """ADR 0016 §3: the owner rewrites the request in outcome words; nobody is asked
    where the code is, and "connect the system" is only for no code connection."""
    snap = with_two(
        notes=[
            note(f"{REPO}:app/rates.py#net", "unlikely"),
            note(f"{REPO}:app/caps.py#cap", "unlikely"),
        ],
        link=stored("not_linked"),
    )
    bundle = _sim(newest=simulation_row(outcome="no_logic"), explorations=[snap])
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.agent, sofia.label, sofia.detail) == (
        "action",
        "LOGIQ",
        "INCEPTIQ couldn't link this to the connected code",
        "Say what people should see change: what a customer gets, what a report shows",
    )
    assert sofia.action is not None
    assert (sofia.action.kind, sofia.action.label, sofia.action.primary) == (
        "edit",
        "Edit request",
        True,
    )
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.detail) == ("waiting", "Sofia can say what should change")
    linked = _sim(newest=simulation_row(outcome="no_logic"), explorations=[with_two()])
    assert stage_of(linked, SOFIA.id).detail == f"It read {REPO}"  # no connect hint
    assert run_of(bundle, SOFIA.id).can_edit  # cancel.edit takes it in review too
    assert not run_of(linked, SOFIA.id).can_edit
    assert not run_of(bundle, LENA.id).can_edit  # the owner or an admin only


def test_rows_13_and_14_approve() -> None:
    ready = simulation_row(guessed=[])
    bundle = _sim(newest=ready, simulation=ready)
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label) == (
        "approve",
        "action",
        "PROTOLAB's results are ready for you to approve",
    )
    assert sofia.detail is not None
    assert sofia.detail.startswith("Results agree on 2 of 3 scenarios")
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.at) == ("Approve the behaviour", "approve")
    assert sofia.secondary is not None  # Re-run beside it, in the header
    assert (sofia.secondary.label, sofia.secondary.kind) == (
        "Re-run",
        "rerun_simulation",
    )
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.label, lena.detail) == (
        "waiting",
        "Waiting on Sofia to approve the behaviour",
        "Finance signs the contract after",
    )
    assert lena.action is not None
    assert (lena.action.label, lena.action.primary) == ("Review the simulation", False)
    assert lena.secondary is None  # Re-run is the owner's or an admin's
    nobody = stage_of(bundle, NOBODY.id)
    assert (nobody.detail, nobody.since_lead, nobody.action) == (
        None,
        "PROTOLAB finished",
        None,
    )
    assert (sofia.since_lead, sofia.mark) == ("finished", "turn")


def test_row_14b_a_stated_rule_waits_before_any_contract() -> None:
    """The user, 24 Nov: no contract until every department has approved the rules
    the requester stated, so nobody is offered Approve while one waits."""
    ready = simulation_row(guessed=[])
    stated = question(3, "comp.credits", "Finance", "stated", routed_to=[LENA.id])
    bundle = _sim(newest=ready, simulation=ready, questions=[*SETTLED, stated])
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.step, sofia.state, sofia.label, sofia.detail) == (
        "approve",
        "waiting",
        "Waiting on Finance to approve a rule you stated",
        "D3 · you approve the behaviour after",
    )
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.primary) == (
        "Review the simulation",
        False,
    )
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.label, lena.detail) == (
        "action",
        "Sofia answered a Finance rule for you to approve",
        "D3 · the contract is built once it's approved",
    )
    assert lena.action is not None
    assert (lena.action.label, lena.action.at) == (
        "Approve 1 stated rule",
        "question:Q-1042-03",
    )
    nobody = stage_of(bundle, NOBODY.id)
    assert (nobody.label, nobody.detail, nobody.action) == (
        "Waiting on Finance to approve a rule the requester stated",
        "D3 · the contract is built after",
        None,
    )


def test_rows_15_and_18_sign_off() -> None:
    bundle = make("awaiting_approvals", contract=contract())
    lena = stage_of(bundle, LENA.id)
    assert (lena.step, lena.state, lena.label, lena.agent) == (
        "contract",
        "action",
        "Contract v1 is ready for Finance to sign",
        "PACTIQ",
    )
    assert (lena.detail, lena.since_lead) == (
        "You sign for Finance · 0 of 1 signed",
        "sent",
    )
    assert lena.action is not None
    assert (lena.action.label, lena.action.tab, lena.action.at) == (
        "Sign contract v1",
        "contract",
        "sign",
    )
    assert lena.action.contract_version == 1
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.label) == ("waiting", "Waiting on Finance to sign")
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.primary) == ("Open contract v1", False)
    assert seen(bundle, NOBODY.id)[3] is None


def test_rows_16_and_17_a_stated_rule() -> None:
    stated = question(3, "comp.credits", "Finance", "stated", routed_to=[LENA.id])
    bundle = make(
        "awaiting_approvals",
        questions=[*SETTLED, stated],
        contract=contract(signer_departments=[]),
    )
    lena = stage_of(bundle, LENA.id)
    assert (lena.state, lena.label) == (
        "action",
        "Sofia answered a Finance rule for you to approve",
    )
    assert lena.detail == "D3 · contract v1 closes once Finance approves it"
    assert lena.action is not None
    assert (lena.action.label, lena.action.at) == (
        "Approve 1 stated rule",
        "question:Q-1042-03",
    )
    sofia = stage_of(bundle, SOFIA.id)
    assert (sofia.state, sofia.label, sofia.detail) == (
        "waiting",
        "Waiting on Finance to approve a rule you stated",
        "D3 · every signature is in",
    )
    assert seen(bundle, NOBODY.id)[2:] == (
        "Waiting on Finance to approve a stated rule",
        None,
    )


def test_row_19_done() -> None:
    signed = _stored(signed_event(LENA.id, [FINANCE]), 9)
    bundle = make(
        "approved_for_dev", contract=contract("signed"), events=[RECEIVED, signed]
    )
    nobody = stage_of(bundle, NOBODY.id)
    assert (nobody.step, nobody.state, nobody.label, nobody.detail) == (
        "contract",
        "done",
        "Contract v1 signed",
        "Approved for development · Finance signed",
    )
    assert nobody.action is not None
    assert (nobody.action.label, nobody.action.primary) == ("Open contract v1", False)
    alone = make("released", contract=contract("signed", approved_alone=True))
    assert seen(alone, SOFIA.id)[2] == "Contract v1 approved by you alone"
    assert stage_of(alone, LENA.id).label == "Contract v1 approved by Sofia alone"
    assert stage_of(alone, LENA.id).detail == "Released"
