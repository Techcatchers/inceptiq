"""Sign-off without a database (ADR 0014 §4): the signer set frozen at build, who may
sign it, what a signature covers in both event shapes, and what still waits."""

import uuid

from pydantic import JsonValue

from core.cr import involved, signoff
from core.cr.areas import Picked
from core.cr.bundle import as_person, may_sign
from core.cr.contract_build import contract_risk
from core.cr.department_cards import approved_alone
from core.cr.tests.fixture import (
    AT,
    CR,
    DEPTS,
    EVENTS,
    KENJI,
    LENA,
    SOFIA,
    TOMAS,
    bundle,
    dept,
    event,
    member_of,
    question,
)
from core.cr.tests.simulation_factory import new_contract
from core.db.cr_rows import ContractRow, FrozenFloor

FINANCE, ENGINEERING = DEPTS["Finance"].id, DEPTS["Engineering"].id
KAI = member_of("kai", "Finance")


def contract(**changes: object) -> ContractRow:
    values = new_contract("SIM-0001", CR.fingerprint or "").model_dump() | {
        "cr_id": CR.id,
        "version": 1,
        "org_id": CR.org_id,
        "status": "in_sign_off",
        "conformance": None,
        "conformance_at": None,
        "created_at": AT,
        "signed_at": None,
    }
    return ContractRow.model_validate(values | changes)


def signature(eid: int, who: uuid.UUID, **data: object) -> object:
    return event(
        eid,
        "contract_signed",
        as_person(who),
        data={"version": 1, "fingerprint": CR.fingerprint} | data,
    )


def test_the_signer_set_is_the_involved_departments_and_the_tagged() -> None:
    said: dict[str, JsonValue] = {
        "text": "Kenji?",
        "mentions": [{"person_id": str(KENJI.id), "asked": []}],
    }
    tag = event(30, "message", as_person(SOFIA.id), data=said)
    found = bundle(
        events=[*EVENTS, tag],
        areas={
            "risk.financial_reporting": Picked(dept("Finance"), "department"),
            "risk.employee_pay": Picked(None, "ambiguous"),
        },
    )
    risk = contract_risk(found, 1)
    made = signoff.signer_set(found, risk)
    assert FINANCE in made.departments  # asked, and the floor's department
    assert made.people == (KENJI.id,)
    assert made.unmatched_floors == (
        FrozenFloor(
            floor="employee_pay", area="risk.employee_pay", verdict="ambiguous"
        ),
    )
    assert not made.approved_alone


def test_nothing_involved_is_approved_alone_at_any_level() -> None:
    quiet = bundle(questions=[], events=EVENTS[:1], areas={})
    made = signoff.signer_set(quiet, contract_risk(quiet, 9))
    assert (made.departments, made.people, made.approved_alone) == ((), (), True)


def test_a_tag_or_a_new_department_grows_the_set() -> None:
    row = contract(signer_departments=[FINANCE])
    same = signoff.SignerSet((FINANCE,), (), ())
    assert signoff.grew(row, same) == []
    more = signoff.SignerSet((FINANCE, ENGINEERING), (KENJI.id,), ())
    assert signoff.grew(row, more) == [ENGINEERING, KENJI.id]


def test_who_may_sign_and_what_a_signature_covers() -> None:
    row = contract(signer_departments=[FINANCE], signer_people=[KENJI.id])
    assigned = question(9, "comp.cap", "Finance", "asked", assignee_id=KAI.id)
    found = bundle(
        contract=row,
        people={**bundle().people, KAI.id: KAI},
        questions=[*bundle().questions, assigned],
    )
    assert may_sign(found, LENA.id) == ({FINANCE: "sign_off"}, False)
    assert may_sign(found, KAI.id) == ({FINANCE: "assignment"}, False)
    assert may_sign(found, KENJI.id) == ({}, True)
    assert may_sign(found, uuid.uuid4()) == ({}, False)
    assert signoff.waiting(found, row) == ([FINANCE], [KENJI.id])
    signed = bundle(
        contract=row,
        events=[
            *EVENTS,
            signature(40, TOMAS.id, departments=[str(FINANCE)], as_person=False),
            signature(41, KENJI.id, departments=[], as_person=True),
        ],
    )
    covered = signoff.signed(signed.events, row)
    assert (covered.departments, covered.people) == ({FINANCE}, {KENJI.id})
    assert signoff.waiting(signed, row) == ([], [])


def test_a_role_shaped_signature_never_counts() -> None:
    """Nothing writes ``data.role`` any more; one left in the ledger counts for nobody."""
    row = contract(signer_departments=[FINANCE])
    old = bundle(
        contract=row, events=[*EVENTS, signature(40, LENA.id, role="comp-owner")]
    )
    assert signoff.signatures(old.events, row) == []
    assert signoff.signed(old.events, row) == signoff.Signed(frozenset(), frozenset())
    assert signoff.waiting(old, row) == ([FINANCE], [])


def test_a_tagged_person_who_left_the_project_lapses() -> None:
    row = contract(signer_people=[KENJI.id])
    gone = KENJI.model_copy(update={"departments": [], "signs_off": []})
    found = bundle(contract=row, people={**bundle().people, KENJI.id: gone})
    assert signoff.waiting(found, row) == ([], [])
    assert may_sign(found, KENJI.id) == ({}, False)


def test_a_stated_answer_is_never_approved_alone_even_with_nobody_in_its_department() -> (
    None
):
    stated = question(1, "rules.region", "HR and Legal", "stated", routed_to=[SOFIA.id])
    found = bundle(questions=[stated], events=EVENTS[:1], areas={})
    made = signoff.signer_set(found, contract_risk(found, 1))
    assert made.departments == (DEPTS["HR and Legal"].id,)  # nobody holds it here
    assert not made.approved_alone


def test_an_assignee_moved_out_of_the_department_signs_nothing() -> None:
    row = contract(signer_departments=[FINANCE])
    assigned = question(9, "comp.cap", "Finance", "asked", assignee_id=KAI.id)
    moved = member_of("kai", "Sales Ops").model_copy(update={"id": KAI.id})
    found = bundle(
        contract=row,
        people={**bundle().people, KAI.id: moved},
        questions=[*bundle().questions, assigned],
    )
    assert may_sign(found, KAI.id) == ({}, False)


def test_a_moved_assignee_signs_only_where_they_are_now_with_how() -> None:
    """Kai was assigned Finance's question, then moved to sign off for Engineering: he
    signs for Engineering by sign-off, and no longer for Finance by assignment."""
    row = contract(signer_departments=[FINANCE, ENGINEERING])
    assigned = question(9, "comp.cap", "Finance", "asked", assignee_id=KAI.id)
    questions = [*bundle().questions, assigned]
    before = bundle(
        contract=row, people={**bundle().people, KAI.id: KAI}, questions=questions
    )
    assert may_sign(before, KAI.id) == ({FINANCE: "assignment"}, False)
    moved = member_of("kai", "Engineering").model_copy(
        update={"id": KAI.id, "signs_off": [ENGINEERING]}
    )
    after = bundle(
        contract=row, people={**bundle().people, KAI.id: moved}, questions=questions
    )
    assert may_sign(after, KAI.id) == ({ENGINEERING: "sign_off"}, False)


def test_the_requester_signs_for_a_department_they_sign_off_for() -> None:
    """Owning the request doesn't stop Sofia signing for
    Finance when she is one of its sign-off people."""
    row = contract(signer_departments=[FINANCE])
    sofia = SOFIA.model_copy(update={"departments": [FINANCE], "signs_off": [FINANCE]})
    found = bundle(contract=row, people={**bundle().people, SOFIA.id: sofia})
    assert found.cr.owner_id == SOFIA.id
    assert may_sign(found, SOFIA.id) == ({FINANCE: "sign_off"}, False)


def test_an_approved_alone_versions_text_is_frozen_at_build() -> None:
    """The Matcher later finds Finance for the floor, and the risk moves: the version
    still reads as built."""
    floor = FrozenFloor(floor="employee_pay", area="risk.employee_pay", verdict="none")
    row = contract(
        approved_alone=True, approved_alone_level="High", unmatched_floors=[floor]
    )
    later = bundle(
        contract=row, areas={"risk.employee_pay": Picked(dept("Finance"), "department")}
    )
    shown = approved_alone(later)
    assert shown is not None
    assert (shown.level, [f.verdict for f in shown.unmatched_floors]) == (
        "High",
        ["none"],
    )
    assert approved_alone(bundle(contract=contract())) is None  # it has signers


def test_the_requesters_own_assign_is_no_tag() -> None:
    """Sofia signs off for Finance and assigns its question to Kai: he decides for
    Finance, and isn't a personal signer; a tag that assigns him would make him one."""
    kai = {"question_id": "Q-1042-01", "assignee": str(KAI.id)}
    by = as_person(SOFIA.id)
    assigned = event(30, "question_assigned", by, data=kai | {"tagged": False})
    assert involved.tagged(bundle(events=[*EVENTS, assigned])) == []
    tag = event(31, "question_assigned", by, data=kai | {"tagged": True})
    assert involved.tagged(bundle(events=[*EVENTS, tag])) == [KAI.id]
