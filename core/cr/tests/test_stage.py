"""The CR's stage, rows 1 to 9 and the steps (10 to
19 are ``test_stage_later``): one case per row and per person it names: Sofia the requester, Lena who signs off for Finance, Aisha who is asked for
Sales Ops, Nobody who isn't involved, and Ada, an admin who isn't the owner."""

import uuid
from datetime import timedelta

import pytest

from core.cr.bundle import Bundle, as_person
from core.cr.run_state import run_of
from core.cr.schemas import CrStage
from core.cr.stage import stage_of
from core.cr.stage_words import LOGIQ_WHY, why
from core.cr.tests import fixture
from core.cr.tests.fixture import (
    AISHA,
    AT,
    CR,
    DEPTS,
    LENA,
    LOGIQ,
    PEOPLE,
    SOFIA,
    event,
    person,
    question,
    run,
)
from core.cr.tests.simulation_factory import (
    FINGERPRINT,
    new_contract,
    simulation_row,
)
from core.db.cr_rows import (
    ContractRow,
    EventRow,
    QuestionRow,
)

NOBODY = person("nobody")
ADA = person("ada").model_copy(update={"app_role": "admin"})
FINANCE = DEPTS["Finance"].id
EVERYONE = {**PEOPLE, NOBODY.id: NOBODY, ADA.id: ADA}
SETTLED = [
    question(1, "comp.policy.by", "Finance", "confirmed", routed_to=[LENA.id]),
    question(2, "crm.deal.amount", "Sales Ops", "confirmed", routed_to=[AISHA.id]),
]
OPEN = [
    SETTLED[0],
    question(2, "crm.deal.amount", "Sales Ops", "asked", routed_to=[AISHA.id]),
]
RECEIVED = event(1, "status_changed", as_person(SOFIA.id), to_status="received")


def _cancelled() -> EventRow:
    return event(
        10, "run_cancelled", as_person(SOFIA.id), reason="Cancelled by Sofia"
    ).model_copy(update={"at": AT + timedelta(seconds=58)})


def make(
    status: str = "awaiting_answers",
    *,
    questions: list[QuestionRow] | None = None,
    events: list[EventRow] | None = None,
    **changes: object,
) -> Bundle:
    cr = CR.model_copy(
        update={"status": status, "fingerprint": FINGERPRINT}
        | {k: v for k, v in changes.items() if k in {"archived_at", "archived_by"}}
    )
    rest: dict[str, object] = {"examples": []}
    rest |= {
        k: v for k, v in changes.items() if k not in {"archived_at", "archived_by"}
    }
    return fixture.bundle(
        cr=cr,
        people=EVERYONE,
        questions=SETTLED if questions is None else questions,
        answers={},
        events=[RECEIVED] if events is None else events,
        **rest,
    )


def contract(status: str = "in_sign_off", **changes: object) -> ContractRow:
    new = new_contract("SIM-0001").model_copy(
        update={"signer_departments": [FINANCE]} | changes
    )
    return ContractRow(
        **new.model_dump(),
        cr_id="CR-1042", version=1, org_id=uuid.uuid4(), status=status,
        conformance=None, conformance_at=None, created_at=AT, signed_at=None,
    )  # fmt: skip


def seen(bundle: Bundle, who: uuid.UUID) -> tuple[str, str, str, str | None]:
    found = stage_of(bundle, who)
    action = found.action.label if found.action else None
    return found.step, found.state, found.label, action


def test_row_1_archived_names_who_and_where_it_was() -> None:
    held = make(archived_at=AT, archived_by=SOFIA.id, questions=OPEN)
    mine = stage_of(held, SOFIA.id)
    assert (mine.step, mine.state, mine.label) == (
        "understand",
        "stopped",
        "Archived by you",
    )
    assert (
        mine.detail == "Nothing runs or asks while it's archived · it was at Understand"
    )
    assert (mine.mark, mine.since, mine.since_lead) == ("closed", AT, None)
    assert mine.action is not None
    assert (mine.action.kind, mine.action.primary) == ("unarchive", False)
    assert seen(held, LENA.id) == ("understand", "stopped", "Archived by Sofia", None)
    assert seen(held, ADA.id)[3] is None  # an admin doesn't unarchive


def test_rows_2_to_4_closed() -> None:
    gone = event(
        9, "status_changed", as_person(SOFIA.id), to_status="withdrawn",
        reason="The Q3 plan replaces this.",
    )  # fmt: skip
    withdrawn = make("withdrawn", events=[RECEIVED, gone])
    assert seen(withdrawn, SOFIA.id) == (
        "understand",
        "stopped",
        "Withdrawn by you",
        None,
    )
    assert stage_of(withdrawn, LENA.id).label == "Withdrawn by Sofia"
    assert stage_of(withdrawn, LENA.id).detail == "“The Q3 plan replaces this.”"
    no = event(
        9,
        "status_changed",
        as_person(LENA.id),
        to_status="rejected",
        reason="Not this year.",
    )
    rejected = stage_of(make("rejected", events=[RECEIVED, no]), NOBODY.id)
    assert (rejected.label, rejected.detail, rejected.mark) == (
        "Rejected by Finance",
        "Lena: “Not this year.”",
        "rejected",
    )
    assert stage_of(withdrawn, LENA.id).mark == "closed"
    moved = event(
        9,
        "status_changed",
        LOGIQ,
        to_status="superseded",
        data={"superseded_by": "CR-1061"},
    )
    replaced = stage_of(make("superseded", events=[RECEIVED, moved]), NOBODY.id)
    assert replaced.label == "Replaced by CR-1061"
    assert replaced.action is not None
    assert (replaced.action.label, replaced.action.at) == ("Open CR-1061", "cr:CR-1061")
    plain = make("superseded", events=[RECEIVED, moved.model_copy(update={"data": {}})])
    assert seen(plain, SOFIA.id)[2:] == ("Replaced", None)


def test_row_5_on_hold_by_whoever_stopped_it() -> None:
    stopped = run(True, "error").model_copy(update={"error_kind": "cancelled_by_user"})
    held = make("on_hold", run=stopped, events=[RECEIVED, _cancelled()])
    mine = stage_of(held, SOFIA.id)
    assert (mine.step, mine.state, mine.label) == (
        "understand",
        "stopped",
        "On hold: you stopped LOGIQ",
    )
    assert (mine.detail, mine.mark, mine.since_lead) == (
        "after 0:58 · nothing more is spent",
        "stopped_run",
        None,
    )
    assert mine.action is not None
    assert mine.secondary is not None
    assert (mine.action.label, mine.action.primary) == ("Edit request", True)
    assert (mine.secondary.label, mine.secondary.primary) == (
        "Run again as written",
        False,
    )
    admin = stage_of(held, ADA.id)  # may_steer: Edit and Run again as today
    assert (admin.label, admin.action is not None) == (
        "On hold: Sofia stopped LOGIQ",
        True,
    )
    lena = stage_of(held, LENA.id)
    assert (lena.label, lena.detail, lena.action) == (
        "On hold: Sofia stopped LOGIQ",
        "It runs again when Sofia runs it",
        None,
    )
    approved = event(5, "behaviour_approved", as_person(SOFIA.id), data={})
    locked = stage_of(
        make("on_hold", run=stopped, events=[RECEIVED, approved, _cancelled()]),
        SOFIA.id,
    )
    assert locked.action is not None
    assert (locked.action.label, locked.action.primary, locked.secondary) == (
        "Run again as written",
        True,
        None,
    )


def test_row_5_after_archive_stopped_logiq_runs_again_first() -> None:
    stopped = run(True, "error").model_copy(update={"error_kind": "cancelled_by_user"})
    archived = event(
        12, "archived", as_person(SOFIA.id), data={"stopped": "understand"}
    )
    back = event(13, "unarchived", as_person(SOFIA.id))
    held = make("on_hold", run=stopped, events=[RECEIVED, _cancelled(), archived, back])
    mine = stage_of(held, SOFIA.id)
    assert mine.label == "LOGIQ stopped when you archived this"
    assert mine.action is not None
    assert mine.secondary is not None
    assert (mine.action.kind, mine.action.primary, mine.secondary.kind) == (
        "run_again",
        True,
        "edit",
    )
    assert (mine.detail, mine.since) == (  # as any stop: when, and after how long
        "after 0:58 · nothing more is spent",
        _cancelled().at,
    )
    assert back.at > _cancelled().at  # the unarchive came later; since is the stop
    assert seen(held, LENA.id)[2:] == ("LOGIQ stopped when Sofia archived this", None)


def test_row_6_logiq_running() -> None:
    reading = make("understanding", run=run(False, None))
    mine = stage_of(reading, SOFIA.id)
    assert (mine.state, mine.label, mine.agent, mine.since) == (
        "running",
        "LOGIQ is reading the request",
        "LOGIQ",
        AT,
    )
    assert mine.action is not None
    assert (mine.action.kind, mine.action.primary) == ("stop", False)
    assert stage_of(reading, LENA.id).action is None
    reopen = event(5, "status_changed", as_person(SOFIA.id), to_status="reopened")
    again = make("reopened", run=run(False, None), events=[RECEIVED, reopen])
    assert stage_of(again, SOFIA.id).label == "LOGIQ is reading your reply"
    assert (run_of(again).rereading, run_of(reading).rereading) == (True, False)
    assert (mine.mark, mine.since_lead) == ("running", None)
    assert stage_of(again, NOBODY.id).label == "LOGIQ is reading Sofia's reply"


def test_row_7_logiq_failed() -> None:
    failed = make("understanding", run=run(True, "error"))
    mine = stage_of(failed, SOFIA.id)
    assert (mine.state, mine.label) == (
        "failed",
        "LOGIQ didn't finish reading the request",
    )
    assert mine.detail == "The model didn't answer in time · nothing is lost"
    assert mine.action is not None
    assert mine.secondary is not None
    assert (mine.action.kind, mine.action.primary, mine.secondary.kind) == (
        "retry",
        True,
        "edit",
    )
    lena = stage_of(failed, LENA.id)
    assert (lena.detail, lena.action) == (
        "The model didn't answer in time · Sofia can try again",
        None,
    )


def test_row_8_the_callers_questions() -> None:
    own = question(5, "comp.start", None, "asked", routed_to=[SOFIA.id])
    asking = make(questions=[*OPEN, own])
    aisha = stage_of(asking, AISHA.id)
    assert (aisha.state, aisha.label, aisha.detail) == (
        "action",
        "LOGIQ asks Sales Ops 1 question",
        "You sign off for Sales Ops",
    )
    assert (aisha.mark, aisha.since, aisha.since_lead) == ("turn", AT, "asked")
    assert aisha.action is not None
    assert (
        aisha.action.label,
        aisha.action.tab,
        aisha.action.at,
        aisha.action.primary,
    ) == (
        "Answer 1 question",
        "foryou",
        "question:Q-1042-02",
        True,
    )
    sofia = stage_of(asking, SOFIA.id)
    assert (sofia.label, sofia.detail) == (
        "LOGIQ has 1 question for you",
        "1 more is with Sales Ops",
    )
    unasked = own.model_copy(update={"asked_at": None})
    bare = stage_of(make(questions=[SETTLED[0], unasked]), SOFIA.id)
    assert (bare.detail, bare.since, bare.since_lead) == (None, None, None)


def test_row_9_waiting_on_someone_else() -> None:
    waiting = make(questions=OPEN)
    sofia = stage_of(waiting, SOFIA.id)
    assert (sofia.state, sofia.label, sofia.detail) == (
        "waiting",
        "Waiting on answers from Sales Ops",
        "1 of 2 answered · you can answer it yourself",
    )
    assert (sofia.mark, sofia.since_lead) == ("waiting", "Aisha was asked")
    assert sofia.action is not None
    assert (sofia.action.label, sofia.action.primary) == ("See the question", False)
    assert seen(waiting, NOBODY.id) == (
        "understand",
        "waiting",
        "Waiting on answers from Sales Ops",
        None,
    )


CASES = [
    make(),
    make(questions=OPEN),
    make("understanding", run=run(False, None)),
    make("understanding", run=run(True, "error")),
    make("in_business_review"),
    make("in_business_review", newest=simulation_row(outcome="no_logic")),
    make("awaiting_approvals", contract=contract()),
    make("approved_for_dev", contract=contract("signed")),
    make("withdrawn"),
    make(archived_at=AT, archived_by=SOFIA.id),
    make("needs_clarification", questions=[]),
    make(questions=[question(1, "comp.policy.by", "Finance", "routed")]),
]


@pytest.mark.parametrize("bundle", CASES)
@pytest.mark.parametrize("who", [SOFIA.id, LENA.id, AISHA.id, NOBODY.id, ADA.id])
def test_four_steps_one_current_and_no_ellipsis(bundle: Bundle, who: uuid.UUID) -> None:
    found: CrStage = stage_of(bundle, who)
    assert [s.key for s in found.steps] == [
        "understand",
        "simulate",
        "approve",
        "contract",
    ]
    assert [s.state for s in found.steps].count("current") == 1
    current = next(s.key for s in found.steps if s.state == "current")
    assert current == found.step
    words = [found.label, found.detail or ""]
    words += [a.label for a in (found.action, found.secondary) if a]
    assert not any("…" in w or "..." in w for w in words)


@pytest.mark.parametrize(
    ("kind", "words"),
    [
        ("linker:TimeoutError", "The model didn't answer in time"),
        ("linker:model_auth", "INCEPTIQ's sign-in to its AI models has expired"),
        ("explorer:APIConnectionError", "A model didn't answer"),
        ("TimeoutError", "The model didn't answer in time"),
    ],
)
def test_a_model_steps_failure_is_worded_never_its_code(kind: str, words: str) -> None:
    assert why(LOGIQ_WHY, kind) == words
