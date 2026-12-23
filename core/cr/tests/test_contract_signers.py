"""PACTIQ's sign-off seam without a database (ADR 0014 §4, §6): what the caller may still
sign, the Contract page's frozen signers, ``approved_alone`` and unmatched floors, what
it waits on (departments, then people, then stated rules), and For you's cards."""

import uuid

from pydantic import JsonValue

from core.cr import contract_cards
from core.cr.areas import Picked
from core.cr.bundle import Bundle, as_person
from core.cr.contract_sign import open_to
from core.cr.contract_view import contract_out
from core.cr.schemas import DepartmentRef, Unapproved
from core.cr.tests import simulation_factory
from core.cr.tests.fixture import (
    AT,
    CR,
    DEPTS,
    EVENTS,
    KENJI,
    LENA,
    PEOPLE,
    SOFIA,
    TOMAS,
    bundle,
    dept,
    event,
    member_of,
    question,
)
from core.cr.tests.simulation_factory import new_contract, simulation_row
from core.db.cr_rows import ContractRow, EventRow, NewEvent

FINANCE, ENGINEERING = DEPTS["Finance"].id, DEPTS["Engineering"].id
SIGNING = CR.model_copy(update={"status": "awaiting_approvals"})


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


def signed_event(
    person: uuid.UUID,
    departments: list[uuid.UUID],
    *,
    as_person: bool = False,
    via: dict[uuid.UUID, str] | None = None,
) -> NewEvent:
    """A signature of v1 at the CR's fingerprint."""
    return simulation_factory.signed_event(
        person,
        departments,
        as_person=as_person,
        via=via,
        fingerprint=CR.fingerprint or "",
    )


def stored(eid: int, new: NewEvent) -> EventRow:
    return EventRow(**new.model_dump(), id=eid, cr_id=CR.id, at=AT)


def signing(row: ContractRow, *signed: NewEvent, **changes: object) -> Bundle:
    events = [*EVENTS, *(stored(40 + i, e) for i, e in enumerate(signed))]
    return bundle(cr=SIGNING, contract=row, events=events, **changes)


def test_a_sign_off_person_or_an_assignee_signs_for_the_department() -> None:
    row = contract(signer_departments=[FINANCE])
    kai = member_of("kai", "Finance")  # in Finance, signs off for nothing
    assigned = question(9, "comp.cap", "Finance", "asked", assignee_id=kai.id)
    found = signing(
        row,
        people={**PEOPLE, kai.id: kai},
        questions=[*bundle().questions, assigned],
    )
    assert open_to(found, LENA.id) == ({FINANCE: "sign_off"}, False)
    assert open_to(found, kai.id) == ({FINANCE: "assignment"}, False)
    assert open_to(found, KENJI.id) == ({}, False)  # Engineering doesn't sign
    who = contract_cards.unsigned(found)
    assert [(u.department and u.department.name, u.person) for u in who] == [
        ("Finance", None)
    ]
    assert {p.display_name for p in who[0].people} == {"Lena", "Tomas", "Kai"}
    done = signing(row, signed_event(kai.id, [FINANCE], via={FINANCE: "assignment"}))
    assert open_to(done, LENA.id) == ({}, False)  # one signature per department
    assert contract_cards.unsigned(done) == []


def test_a_tagged_person_signs_themselves_after_their_department() -> None:
    row = contract(signer_departments=[FINANCE], signer_people=[LENA.id])
    done = signing(row, signed_event(TOMAS.id, [FINANCE]))
    assert open_to(done, LENA.id) == ({}, True)
    card = contract_cards.sign_card(done, LENA.id)
    assert card is not None
    assert (card.departments, card.as_person) == ([], True)
    out = contract_out(simulation_row(), [row], done, caller=LENA.id)
    assert [(w.department, w.person and w.person.id) for w in out.waiting_on] == [
        (None, LENA.id)
    ]
    assert out.can_sign is not None
    assert (out.can_sign.departments, out.can_sign.as_person) == ([], True)


def test_one_press_counts_for_the_department_and_the_person() -> None:
    row = contract(signer_departments=[ENGINEERING], signer_people=[KENJI.id])
    before = signing(row)
    card = contract_cards.sign_card(before, KENJI.id)
    assert card is not None
    assert ([d.id for d in card.departments], card.as_person) == ([ENGINEERING], True)
    after = signing(row, signed_event(KENJI.id, [ENGINEERING], as_person=True))
    assert contract_cards.sign_card(after, KENJI.id) is None
    out = contract_out(simulation_row(), [row], after)
    assert [(s.departments, s.as_person, s.via) for s in out.signatures] == [
        ([ENGINEERING], True, {ENGINEERING: "sign_off"})
    ]
    assert out.waiting_on == []
    shown = contract_cards.contract_card(after, KENJI.id)
    assert shown is not None
    assert (shown.signed, shown.signers, shown.my_signature) == (2, 2, AT)


def test_waiting_on_lists_departments_then_people_then_stated_rules() -> None:
    row = contract(signer_departments=[FINANCE, ENGINEERING], signer_people=[TOMAS.id])
    stated = Unapproved(
        question_id="Q-1042-04",
        label="D4",
        department=DepartmentRef(id=DEPTS["HR and Legal"].id, name="HR and Legal"),
        asked=[],
        asked_at=None,
    )
    out = contract_out(simulation_row(), [row], signing(row), unapproved=[stated])
    assert [
        (
            w.label,
            w.department and w.department.name,
            w.person and w.person.id,
            sorted(p.display_name for p in w.people),
        )
        for w in out.waiting_on
    ] == [
        ("v1", "Finance", None, ["Lena", "Tomas"]),
        ("v1", "Engineering", None, ["Kenji"]),
        ("v1", None, TOMAS.id, ["Tomas"]),
        ("D4", "HR and Legal", None, []),
    ]
    assert [(s.department and s.department.name, s.person) for s in out.signers][
        :2
    ] == [("Finance", None), ("Engineering", None)]


def test_approved_alone_and_its_unmatched_floors_are_the_frozen_rows() -> None:
    frozen = {
        "floor": "employee_pay",
        "area": "risk.employee_pay",
        "verdict": "ambiguous",
    }
    row = contract(
        approved_alone=True, approved_alone_level="High", unmatched_floors=[frozen]
    )
    # the Matcher later finds Finance for the area: the version still reads as built
    found = signing(
        row, areas={"risk.employee_pay": Picked(dept("Finance"), "department")}
    )
    out = contract_out(simulation_row(), [row], found)
    assert (out.approved_alone, out.signers, out.waiting_on) == (True, [], [])
    assert [f.model_dump() for f in out.unmatched_floors] == [
        {"floor": "employee_pay", "area": "risk.employee_pay", "verdict": "ambiguous"}
    ]


def test_a_tag_mid_sign_off_doesnt_change_the_frozen_signers() -> None:
    """The supersede is the loop's: the contract reads only the version's set."""
    row = contract(signer_departments=[FINANCE])
    said: dict[str, JsonValue] = {
        "text": "Kenji, please sign too",
        "mentions": [{"person_id": str(KENJI.id), "asked": []}],
    }
    tag = event(60, "message", as_person(SOFIA.id), data=said)
    found = bundle(cr=SIGNING, contract=row, events=[*EVENTS, tag])
    out = contract_out(simulation_row(), [row], found, caller=KENJI.id)
    assert [(s.department and s.department.id, s.person) for s in out.signers] == [
        (FINANCE, None)
    ]
    assert out.can_sign is None
    assert contract_cards.sign_card(found, KENJI.id) is None


def test_a_tagged_person_who_left_is_lapsed_and_not_waited_on() -> None:
    row = contract(signer_people=[KENJI.id])
    gone = KENJI.model_copy(update={"departments": [], "signs_off": []})
    found = signing(row, people={**PEOPLE, KENJI.id: gone})
    out = contract_out(simulation_row(), [row], found)
    assert [(s.person and s.person.id, s.lapsed) for s in out.signers] == [
        (KENJI.id, True)
    ]
    assert out.waiting_on == []
    assert contract_cards.unsigned(found) == []


def test_the_contract_card_is_for_the_owner_and_anyone_who_may_sign() -> None:
    row = contract(signer_departments=[FINANCE])
    found = signing(row)
    assert contract_cards.contract_card(found, SOFIA.id) is not None  # the owner
    assert contract_cards.contract_card(found, TOMAS.id) is not None  # Finance
    assert contract_cards.contract_card(found, KENJI.id) is None  # Engineering
    assert contract_cards.contract_card(found, uuid.uuid4()) is None


def test_a_mixed_press_stores_how_each_department_was_signed() -> None:
    """Kenji signs off for Engineering and, in Finance too, was assigned its question."""
    row = contract(signer_departments=[FINANCE, ENGINEERING])
    assigned = question(9, "comp.cap", "Finance", "asked", assignee_id=KENJI.id)
    kenji = KENJI.model_copy(update={"departments": [ENGINEERING, FINANCE]})
    team = {**PEOPLE, KENJI.id: kenji}
    before = signing(row, questions=[*bundle().questions, assigned], people=team)
    how = {FINANCE: "assignment", ENGINEERING: "sign_off"}
    assert open_to(before, KENJI.id) == (how, False)
    pressed = signed_event(KENJI.id, [FINANCE, ENGINEERING], via=dict(how))
    after = signing(
        row, pressed, questions=[*bundle().questions, assigned], people=team
    )
    out = contract_out(simulation_row(), [row], after)
    assert [(s.departments, s.via) for s in out.signatures] == [
        ([FINANCE, ENGINEERING], how)
    ]


def test_a_person_only_press_stores_no_department_way() -> None:
    row = contract(signer_departments=[FINANCE], signer_people=[TOMAS.id])
    done = signing(
        row,
        signed_event(LENA.id, [FINANCE]),
        signed_event(TOMAS.id, [], as_person=True, via={}),
    )
    out = contract_out(simulation_row(), [row], done)
    assert [
        (s.person_id, s.departments, s.as_person, s.via) for s in out.signatures
    ] == [
        (LENA.id, [FINANCE], False, {FINANCE: "sign_off"}),
        (TOMAS.id, [], True, {}),
    ]


def test_the_contract_card_counts_no_lapsed_person() -> None:
    row = contract(signer_departments=[FINANCE], signer_people=[KENJI.id])
    gone = KENJI.model_copy(update={"departments": [], "signs_off": []})
    found = signing(row, people={**PEOPLE, KENJI.id: gone})
    card = contract_cards.contract_card(found, SOFIA.id)
    assert card is not None
    assert (card.signed, card.signers) == (0, 1)
