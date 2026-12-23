"""``CrStage.waiting_on``: whom a
stage waits on, by ID, so Requests' Waiting on filter never reads the stage's words.
The people are ``test_stage``'s."""

from core.cr.schemas import WaitsOn
from core.cr.stage import stage_of
from core.cr.stage_base import needs_you
from core.cr.tests.fixture import AISHA, DEPTS, LENA, SOFIA, question, run
from core.cr.tests.simulation_factory import simulation_row
from core.cr.tests.test_stage import FINANCE, NOBODY, OPEN, SETTLED, contract, make

YOU = WaitsOn(kind="you", id=None, name="you")
SALES = DEPTS["Sales Ops"]


def _on(kind: str, id_: object, name: str) -> WaitsOn:
    return WaitsOn.model_validate({"kind": kind, "id": id_, "name": name})


def test_a_question_waits_on_its_department_and_the_asked_on_themselves() -> None:
    waiting = make(questions=OPEN)
    assert stage_of(waiting, SOFIA.id).waiting_on == [
        _on("department", SALES.id, "Sales Ops")
    ]
    own = question(5, "comp.start", None, "asked", routed_to=[SOFIA.id])
    assert stage_of(make(questions=[*OPEN, own]), AISHA.id).waiting_on == [YOU]


def test_a_question_with_no_department_waits_on_its_people() -> None:
    loose = question(2, "crm.deal.amount", None, "asked", routed_to=[AISHA.id])
    found = stage_of(make(questions=[SETTLED[0], loose]), NOBODY.id)
    assert found.waiting_on == [_on("person", AISHA.id, "Aisha")]


def test_a_running_agent_is_what_it_waits_on() -> None:
    running = stage_of(make("understanding", run=run(False, None)), NOBODY.id)
    assert running.waiting_on == [_on("agent", None, "LOGIQ")]


def test_sign_off_waits_on_the_signer_department() -> None:
    bundle = make("awaiting_approvals", contract=contract())
    assert stage_of(bundle, SOFIA.id).waiting_on == [
        _on("department", FINANCE, "Finance")
    ]
    lena = stage_of(bundle, LENA.id)
    assert (lena.waiting_on, needs_you(lena.action)) == ([YOU], True)


def test_the_owners_approval_waits_on_the_owner() -> None:
    ready = simulation_row(guessed=[])
    bundle = make("in_business_review", newest=ready, simulation=ready)
    assert stage_of(bundle, LENA.id).waiting_on == [_on("person", SOFIA.id, "Sofia")]
    assert stage_of(bundle, SOFIA.id).waiting_on == [YOU]


def test_a_stated_rule_waits_on_its_department() -> None:
    ready = simulation_row(guessed=[])
    stated = question(3, "comp.credits", "Finance", "stated", routed_to=[LENA.id])
    bundle = make(
        "in_business_review",
        newest=ready,
        simulation=ready,
        questions=[*SETTLED, stated],
    )
    assert stage_of(bundle, SOFIA.id).waiting_on == [
        _on("department", FINANCE, "Finance")
    ]


def test_nothing_waits_on_anyone_when_done_or_stopped() -> None:
    done = make("approved_for_dev", contract=contract("signed"))
    assert stage_of(done, SOFIA.id).waiting_on == []
    stopped = stage_of(make("withdrawn"), SOFIA.id)
    assert (stopped.waiting_on, needs_you(stopped.action)) == ([], False)


def test_stop_is_never_needs_you() -> None:
    running = stage_of(make("understanding", run=run(False, None)), SOFIA.id)
    assert running.action is not None
    assert running.action.kind == "stop"
    assert not needs_you(running.action)


def test_a_failed_run_waits_on_the_owner_for_whoever_cant_steer() -> None:
    failed = make("understanding", run=run(True, "error"))
    assert stage_of(failed, LENA.id).waiting_on == [_on("person", SOFIA.id, "Sofia")]
    assert stage_of(failed, SOFIA.id).waiting_on == [YOU]  # her Try again
