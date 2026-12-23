"""People (PRD 03 §1.5, §3, ADR 0014 §4): the owner is accountable; the departments the
CR asked, the requester's stated answers and mentions are consulted; a fired floor
brings in its area's department "by policy", and the level alone brings nobody; a
tagged person signs; everyone else is "not involved" with a reason."""

import uuid

from core.risk.raci import Asked, CodeOwner, Crew, Involvement, involvement, policy
from core.risk.routing import Dept, Holder
from core.risk.rubric import Evidence, Fact, assess

OWNER, LENA, TOMAS, KENJI, KAI = (uuid.uuid4() for _ in range(5))
FINANCE = Dept(id=uuid.uuid4(), name="Finance")
ENGINEERING = Dept(id=uuid.uuid4(), name="Engineering")
HR = Dept(id=uuid.uuid4(), name="HR")


def holder(person: uuid.UUID, *signs: Dept, member_of: tuple[Dept, ...] = ()) -> Holder:
    ids = frozenset(d.id for d in (*signs, *member_of))
    return Holder(id=person, departments=ids, signs_off=frozenset(d.id for d in signs))


MEMBERS = (
    holder(LENA, FINANCE),
    holder(TOMAS, FINANCE),
    holder(KENJI, ENGINEERING),
    holder(KAI, member_of=(FINANCE,)),
)
CREW = Crew(members=MEMBERS, departments=(FINANCE, ENGINEERING, HR))
HIGH = assess(
    Evidence(
        change_type="logic_change",
        employee_pay=Fact(value=True, quote="commission"),
        financial_reporting=Fact(value=True, quote="commission"),
        open_answers=4,
    )
)
FLOORS = {
    "risk.financial_reporting": FINANCE,
    "risk.employee_pay": None,  # nothing matched
    "risk.sensitive_attribute": HR,
}


def _rows(found: list[Involvement], name: str) -> list[Involvement]:
    return [p for p in found if p.department and p.department.name == name]


def test_cr_1042s_people() -> None:
    asked = [
        Asked(label="D1", department=FINANCE.id, routed_to=(LENA,), answered=True),
    ]
    crew = CREW.model_copy(update={"floor_departments": FLOORS})
    found = involvement(OWNER, crew, asked, HIGH)
    owner = found[0]
    assert (owner.person, owner.kind, owner.signs) == (
        OWNER,
        "requirement-owner",
        False,
    )
    finance = _rows(found, "Finance")
    assert {(p.person, p.raci, p.signs, p.signs_off) for p in finance} == {
        (LENA, "consulted", True, True),
        (TOMAS, "consulted", True, True),
        (KAI, "consulted", False, False),  # in Finance, doesn't sign off
    }
    assert {p.reason for p in finance} == {"Asked D1"}
    engineering = _rows(found, "Engineering")
    assert [(p.raci, p.involved) for p in engineering] == [("not_involved", False)]
    hr = _rows(found, "HR")  # the sensitive-attribute floor didn't fire
    assert [(p.person, p.raci) for p in hr] == [(None, "not_involved")]
    assert hr[0].reason.endswith("nobody in HR signs off")


def test_a_fired_floor_brings_its_department_in_by_policy() -> None:
    """The financial-reporting floor's area matched Finance: by policy, with the
    floor's reason; employee pay matched nothing, so brings nobody; the level alone
    brings nobody either."""
    crew = CREW.model_copy(update={"floor_departments": FLOORS})
    found = involvement(OWNER, crew, [], HIGH)
    finance = _rows(found, "Finance")
    assert {p.raci for p in finance} == {"by_policy"}
    assert {p.reason for p in finance} == {
        "It changes figures reported in the financial statements"
    }
    assert policy(HIGH, FLOORS) == {
        FINANCE.id: "It changes figures reported in the financial statements"
    }
    assert policy(None, FLOORS) == {}
    assert {p.raci for p in _rows(found, "Engineering")} == {"not_involved"}


def test_code_owners_are_responsible_after_the_owner() -> None:
    paths = tuple(f"erp/commission/{n}.py" for n in "abcd")
    owners = (
        CodeOwner(kind="member", name="kenji", person=KENJI, paths=paths[:1]),
        CodeOwner(kind="team", name="@acme/payroll", person=None, paths=paths),
        CodeOwner(
            kind="external_accountable", name="Vendor Dev", person=None, paths=paths[:2]
        ),
    )
    found = involvement(OWNER, CREW.model_copy(update={"owners": owners}), [], HIGH)
    assert found[0].raci == "accountable"
    responsible = [p for p in found if p.raci == "responsible"]
    assert [p.person for p in responsible] == [KENJI, None, None]
    assert responsible[0].reason == "Wrote much of erp/commission/a.py"
    assert responsible[1].reason.endswith("and 1 more")
    assert "nothing is routed to them" in responsible[2].reason
    assert all(p.involved and not p.signs for p in responsible)


def test_proposed_isnt_consulted_stated_mentioned_and_tagged_are() -> None:
    """ADR 0010 §7: a proposal names its department without involving it; a stated
    answer's department approves it; a mentioned department is consulted; a tagged
    person signs themselves (ADR 0014 §4)."""
    asked = [
        Asked(label="D1", department=FINANCE.id, routed_to=(LENA,), answered=False),
        Asked(
            label="D2",
            department=FINANCE.id,
            routed_to=(OWNER,),
            answered=False,
            kind="stated",
        ),
        Asked(
            label="D3",
            department=ENGINEERING.id,
            routed_to=(OWNER,),
            answered=False,
            kind="proposed",
        ),
    ]
    crew = CREW.model_copy(update={"mentioned": (HR.id,), "tagged": (KAI, OWNER)})
    found = involvement(OWNER, crew, asked, None)
    reasons = {
        p.department.name: (p.raci, p.reason) for p in found if p.department is not None
    }
    assert reasons["Finance"] == (
        "consulted",
        "Asked D1; Approves D2, stated by the requester",
    )
    assert reasons["Engineering"] == ("not_involved", "Suggested for D3; not asked")
    assert reasons["HR"] == (
        "consulted",
        "Mentioned by the requester; nobody in HR signs off",
    )
    tagged = [p for p in found if p.kind == "tagged"]
    assert [(p.person, p.signs, p.raci) for p in tagged] == [(KAI, True, "consulted")]


def test_a_stated_answers_department_is_involved_even_with_nobody_in_it() -> None:
    """A department no business user holds still signs a stated answer: it's listed
    from the org's departments, so the version is never approved alone."""
    legal = Dept(id=uuid.uuid4(), name="Legal")
    asked = [
        Asked(
            label="D1",
            department=legal.id,
            routed_to=(OWNER,),
            answered=False,
            kind="stated",
        )
    ]
    crew = CREW.model_copy(update={"named": {legal.id: legal}})
    rows = [p for p in involvement(OWNER, crew, asked, None) if p.department == legal]
    assert [(p.person, p.raci, p.involved) for p in rows] == [(None, "consulted", True)]
    assert rows[0].reason.endswith("nobody in Legal signs off")


def test_the_requester_signs_for_a_department_she_signs_off_for() -> None:
    """She's listed as its signer, not left out; as a plain
    member she isn't listed."""
    asked = [
        Asked(label="D1", department=FINANCE.id, routed_to=(OWNER,), answered=True)
    ]
    signing = CREW.model_copy(update={"members": (*MEMBERS, holder(OWNER, FINANCE))})
    finance = _rows(involvement(OWNER, signing, asked, None), "Finance")
    assert (OWNER, True, True) in {(p.person, p.signs, p.signs_off) for p in finance}
    plain = holder(OWNER, member_of=(ENGINEERING,))
    member = CREW.model_copy(update={"members": (*MEMBERS, plain)})
    rows = _rows(involvement(OWNER, member, asked, None), "Engineering")
    assert OWNER not in {p.person for p in rows}
