"""A CR-1042 ``Bundle`` built in memory, for the view tests: no database."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from pydantic import JsonValue

from core.cr.bundle import LOGIQ, PACTIQ, Bundle, as_person
from core.db.cr_rows import (
    AgentRunRow,
    AnswerRow,
    CrRow,
    DecisionRow,
    EventRow,
    ExampleRow,
    QuestionRow,
    RiskRow,
)
from core.db.people_rows import Department
from core.db.rows import Member
from core.risk.routing import Dept

AT = datetime(2026, 11, 13, 9, 2, tzinfo=UTC)
ORG, PROJECT = uuid.uuid4(), uuid.uuid4()
NAMES = ("Finance", "Sales Ops", "Engineering", "HR and Legal", "Operations", "IT")
"""The org's departments, in the pickers' order."""
DEPTS = {
    name: Department(id=uuid.uuid5(uuid.NAMESPACE_URL, name), name=name)
    for name in NAMES
}


def dept_ids(names: Sequence[str]) -> list[uuid.UUID]:
    """The named departments, each once, in the given order."""
    return [DEPTS[n].id for n in dict.fromkeys(names)]


def dept(name: str) -> Dept:
    return Dept(id=DEPTS[name].id, name=name)


def holding(member: Member, *names: str) -> Member:
    """``member`` signing off for the named departments."""
    return member.model_copy(
        update={"departments": dept_ids(names), "signs_off": dept_ids(names)}
    )


def person(login: str, *names: str) -> Member:
    """A business user signing off for the named departments; with none, a person of
    the org in no department."""
    plain = Member(
        id=uuid.uuid4(),
        login=login,
        display_name=login.title(),
        app_role="editor",
        identities={},
        last_seen_at=None,
    )
    return holding(plain, *names)


SOFIA = person("sofia")
LENA = person("lena", "Finance")
AISHA = person("aisha", "Sales Ops")
TOMAS = person("tomas", "Finance")
KENJI = person("kenji", "Engineering")
PEOPLE = {p.id: p for p in (SOFIA, LENA, AISHA, TOMAS, KENJI)}
OPTIONS: list[JsonValue] = [
    {
        "id": "close",
        "text": "The close date",
        "rules": {"policy_by": "close"},
        "consequence": {
            "example_id": "DL-4471",
            "basis_cents": 30_000_000,
            "rate_bp": 800,
            "payout_cents": 2_400_000,
            "steps": [],
        },
    },
    {
        "id": "booking",
        "text": "The booking date",
        "rules": {"policy_by": "booking"},
        "consequence": {
            "example_id": "DL-4471",
            "basis_cents": 30_000_000,
            "rate_bp": 600,
            "payout_cents": 1_800_000,
            "steps": [],
        },
    },
]


def question(
    seq: int, key: str, department: str | None, status: str, **extra: object
) -> QuestionRow:
    """A CR-1042 question of the named department (``None``: the requester's)."""
    values: dict[str, object] = {
        "id": f"Q-1042-{seq:02d}",
        "cr_id": "CR-1042",
        "seq": seq,
        "key": key,
        "scope": {},
        "text": f"About {key}?",
        "detector": "vague",
        "why": "It changes the payout.",
        "blocking": True,
        "options": OPTIONS,
        "department_id": DEPTS[department].id if department else None,
        "routed_to": [],
        "routing_reason": f"{key} is {department or 'the requester'}'s",
        "status": status,
        "asked_at": AT,
    }
    return QuestionRow.model_validate(values | extra)


def decision(did: str, key: str, by: uuid.UUID | None, cr_id: str) -> DecisionRow:
    return DecisionRow(
        id=did,
        key=key,
        scope={},
        value="The close date",
        department_id=DEPTS["Finance"].id,
        decided_by=by,
        rules={"policy_by": "close"},
        cr_id=cr_id,
        decided_at=AT,
        valid_from=None,
        superseded_by=None,
        status="confirmed",
    )


def event(eid: int, kind: str, actor: str, **extra: object) -> EventRow:
    values: dict[str, object] = {
        "id": eid,
        "cr_id": "CR-1042",
        "type": kind,
        "actor": actor,
        "at": AT + timedelta(minutes=eid),
    }
    return EventRow.model_validate(values | extra)


CR = CrRow(
    id="CR-1042",
    org_id=ORG,
    project_id=PROJECT,
    title="Pay 8% commission on closed deals",
    text="Pay 8% commission on closed deals, net of customer credits, from next quarter.",
    change_type="logic_change",
    status="awaiting_answers",
    status_at=AT,
    card_version=2,
    fingerprint="f" * 64,
    facts={
        "employee_pay": {"value": True, "quote": "commission"},
        "financial_reporting": {"value": True, "quote": "Pay 8% commission"},
    },
    owner_id=SOFIA.id,
    idempotency_key=None,
    created_at=AT,
)
QUESTIONS = [
    question(
        1,
        "comp.policy.by",
        "Finance",
        "confirmed",
        routed_to=[LENA.id],
        decision_id="D-0143",
    ),
    question(2, "crm.deal.amount", "Sales Ops", "asked", routed_to=[AISHA.id]),
    question(
        3,
        "finance.credits.reduce_basis",
        "Finance",
        "reused",
        decision_id="D-0142",
    ),
    question(4, "finance.credits.on_account", "HR and Legal", "routed"),
]
ANSWERS = {
    "Q-1042-01": [
        AnswerRow(
            id=uuid.uuid4(),
            question_id="Q-1042-01",
            person_id=LENA.id,
            option_id="close",
            other_text=None,
            card_version=1,
            at=AT,
        )
    ],
}
DECISIONS = {
    "D-0143": decision("D-0143", "comp.policy.by", LENA.id, "CR-1042"),
    "D-0142": decision("D-0142", "finance.credits.reduce_basis", None, "CR-0991"),
}
EVENTS = [
    event(1, "status_changed", as_person(SOFIA.id), to_status="received"),
    event(
        2,
        "finding",
        LOGIQ,
        data={
            "text": "Three phrases can be read more than one way.",
            "understood": "8% on closed deals",
            "cant_tell": ["which date decides"],
            "question_ids": ["Q-1042-01", "Q-1042-02"],
            "status": "needs_clarification",
            "slots": [
                {
                    "slot": "change.to",
                    "state": "filled",
                    "value": "8%",
                    "label": "stated",
                    "confidence": 0.9,
                    "sources": ["Pay 8%"],
                }
            ],
        },
    ),
    event(
        3,
        "message",
        as_person(LENA.id),
        data={"answer": {"label": "D1", "text": "The close date"}},
    ),
    event(
        4, "message", as_person(AISHA.id), data={"answer": {"label": "D2", "text": "x"}}
    ),
    event(
        5,
        "finding",
        PACTIQ,
        reason="Risk is 4 · High, provisional.",
        data={"kind": "risk", "text": "Risk is 4 · High, provisional."},
    ),
    event(
        6,
        "status_changed",
        LOGIQ,
        from_status="needs_clarification",
        to_status="awaiting_answers",
    ),
    event(7, "behaviour_approved", as_person(SOFIA.id), data={"fingerprint": "f" * 64}),
    event(8, "message", as_person(SOFIA.id), data={"text": "Also Q3"}),
]
RISK = RiskRow(
    cr_id="CR-1042",
    fingerprint="f" * 64,
    phase="provisional",
    impact=5,
    likelihood=3,
    level="High",
    drivers=[
        {
            "factor": "criticality",
            "score": 5,
            "evidence": "Commission expense is financial reporting",
        }
    ],
    floors=[
        {
            "floor": "financial_reporting",
            "at_least": "High",
            "reason": "Commission expense affects financial reporting",
            "area": "risk.financial_reporting",
        }
    ],
    unmeasured=["money", "people"],
    duration_estimate="1-3 weeks",
    at=AT,
)
EXAMPLE = ExampleRow(
    id="DL-4471",
    project_id=PROJECT,
    kind="normal",
    title="DL-4471",
    inputs={},
    readings=[],
    exercises=[],
    source="synthetic",
)


def run(ended: bool, outcome: str | None) -> AgentRunRow:
    return AgentRunRow(
        id=uuid.uuid4(),
        cr_id="CR-1042",
        agent="LOGIQ",
        version="0.1.0",
        model="workhorse",
        prompt_hash=None,
        tokens_in=0,
        tokens_out=0,
        cost_microusd=0,
        trace_id=None,
        started_at=AT,
        ended_at=AT if ended else None,
        outcome=outcome,
        error_kind="timeout" if outcome == "error" else None,
    )


def bundle(**changes: object) -> Bundle:
    values: dict[str, object] = {
        "cr": CR,
        "people": PEOPLE,
        "questions": QUESTIONS,
        "answers": ANSWERS,
        "decisions": DECISIONS,
        "events": EVENTS,
        "risk": RISK,
        "run": run(True, "ok"),
        "examples": [EXAMPLE],
        "settings": {},
        "departments": {d.id: d for d in DEPTS.values()},
    }
    return Bundle(**(values | changes))  # pyright: ignore[reportArgumentType]


def member_of(login: str, *names: str) -> Member:
    """A business user in the named departments who signs off for none."""
    return person(login, *names).model_copy(update={"signs_off": []})
