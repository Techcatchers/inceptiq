"""Everything a CR's views and its loop read, loaded at once, and the conversions from
rows to the API's models (ADR 0004 §7). One CR is small: a request loads all of it.

Note: one query per table per request; page events once a CR outgrows a screen.
"""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import get_args

from pydantic import JsonValue

from core.agents.logiq import agent as logiq
from core.cr import areas
from core.cr.areas import Picked
from core.cr.contract_signers import Via
from core.cr.question_states import ASKABLE, SETTLED
from core.cr.schemas import (
    Actor,
    DepartmentRef,
    PersonRef,
    RiskBadge,
)
from core.cr.snapshot import (
    chosen_ids,
    code_evidence,
    failed_reads,
    mapped,
    path_of,
    snapshot,
)
from core.db import Session
from core.db.cr_rows import (
    AgentRunRow,
    AnswerRow,
    ClosedContract,
    ContractRow,
    CrRow,
    DecisionEventRow,
    DecisionRow,
    EventRow,
    ExampleRow,
    ExplorationRow,
    QuestionRow,
    RiskRow,
    SimulationRow,
)
from core.db.people_rows import Department
from core.db.repos import (
    business_users,
    contracts,
    crs,
    decisions,
    departments,
    examples,
    explorations,
    graph,
    profile,
    questions,
    simulations,
)
from core.db.rows import FileFacts, Member, Person
from core.risk.routing import FLOOR_AREAS
from core.risk.rubric import (
    CODE_BOUNDS,
    LABELS,
    OPEN_ANSWER_BOUNDS,
    Bounds,
    ChangeType,
    Evidence,
    Fact,
    Label,
)

LOGIQ = f"agent:LOGIQ@{logiq.VERSION}"
PACTIQ = "agent:PACTIQ@0.1.0"  # Note: PACTIQ has no agent yet, so no VERSION to read
"""Risk rows carry PACTIQ, whose rater is code (03 §2.3)."""
ARCHIVED = "This request is archived"
"""The 409 for a write to an archived CR: unarchive it first."""
CODE_KEY = "code."
"""Code questions: out of the fingerprint, the open answers and behaviour (ADR 0007)."""
CHANGE_TYPES: tuple[ChangeType, ...] = get_args(ChangeType.__value__)
KEPT = "kept"
"""A person's kept record (ADR 0012 §4): in the fingerprint, never an engine input."""


def as_person(person_id: uuid.UUID) -> str:
    return f"person:{person_id}"


def label(question: QuestionRow) -> str:
    return f"D{question.seq}"


@dataclass(frozen=True)
class Bundle:
    cr: CrRow
    people: Mapping[uuid.UUID, Member]
    questions: Sequence[QuestionRow]
    answers: Mapping[str, Sequence[AnswerRow]]
    """Per question, oldest first."""
    decisions: Mapping[str, DecisionRow]
    events: Sequence[EventRow]
    risk: RiskRow | None
    run: AgentRunRow | None
    examples: Sequence[ExampleRow]
    settings: Mapping[str, JsonValue]
    """``org.settings``: the risk thresholds and open-answer bounds."""
    explorations: Sequence[ExplorationRow] = ()
    """Newest first."""
    facts: Sequence[FileFacts] = ()
    """The snapshot's files' facts, read now: owners change after a sync."""
    simulation: SimulationRow | None = None
    """The newest ``ok`` simulation at the CR's fingerprint (ADR 0012 §8.7)."""
    newest: SimulationRow | None = None
    """The newest simulation at the CR's fingerprint, whatever its state: the stage
    reads a run in progress, failed or with no logic."""
    open: SimulationRow | None = None
    """The CR's newest simulation still open (running or evaluating) at any
    fingerprint (ADR 0012 §12.15 f): nothing is approvable while one is. Every guard
    reads this one field, so the stage, For you and Approve agree."""
    simulation_queued: bool = False
    """A simulate job is queued at the fingerprint and hasn't opened its row yet (the CR
    page reads the queue, ``prototype.queued``): the stage shows PROTOLAB simulating,
    not the run before it."""
    contract: ContractRow | None = None
    """The current contract version, not superseded (ADR 0012 §8.6's cards)."""
    departments: Mapping[uuid.UUID, Department] = field(
        default_factory=dict[uuid.UUID, Department]
    )
    """The org's departments, by ID (ADR 0014 §1)."""
    areas: Mapping[str, Picked] = field(default_factory=dict[str, Picked])
    """The floors' areas as the Matcher's cache holds them (ADR 0014 §2)."""
    retired: Mapping[str, DecisionEventRow] = field(
        default_factory=dict[str, DecisionEventRow]
    )
    """A held, retired decision's latest retire event, by decision ID (ADR 0017 §5)."""
    closed: Sequence[ClosedContract] = ()
    """The project's closed contract versions, oldest close first, the CR's own and
    its follow-ups' too: ``core.cr.coverage`` leaves those out (ADR 0015 §3)."""

    @property
    def owner(self) -> Member:
        return self.people[self.cr.owner_id]


async def load(session: Session, cr: CrRow) -> Bundle:
    asked = await questions.list_questions(session, cr.id)
    answers: dict[str, list[AnswerRow]] = {q.id: [] for q in asked}
    for answer in await questions.list_answers(session, [q.id for q in asked]):
        answers[answer.question_id].append(answer)
    ids = [q.decision_id for q in asked if q.decision_id]
    held = await decisions.get_decisions(session, ids)
    gone = [d.id for d in held.values() if d.status == "retired"]
    explored = await explorations.list_explorations(session, cr.id)
    fp = cr.fingerprint
    return Bundle(
        cr=cr,
        people={
            p.id: p
            for p in await business_users.list_members(
                session, cr.org_id, cr.project_id
            )
        },
        questions=asked,
        answers=answers,
        decisions=held,
        retired={e.decision_id: e for e in await decisions.events(session, gone)},
        events=await crs.list_events(session, cr.id),
        risk=await crs.latest_risk(session, cr.id),
        run=await crs.latest_run(session, cr.id),
        examples=await examples.list_examples(session, cr.project_id, cr.id),
        settings=await profile.org_settings(session, cr.org_id),
        explorations=explored,
        facts=await _facts(session, cr, snapshot(explored)),
        simulation=await simulations.latest(session, cr.id, fp, ok_only=True)
        if fp
        else None,
        newest=await simulations.latest(session, cr.id, fp) if fp else None,
        open=await simulations.open_on(session, cr.id),
        contract=await contracts.current(session, cr.id),
        departments={
            d.id: d for d in await departments.list_departments(session, cr.org_id)
        },
        areas=await areas.picks(session, cr.project_id, list(FLOOR_AREAS)),
        closed=await contracts.closed(session, cr.project_id),
    )


async def _facts(
    session: Session, cr: CrRow, row: ExplorationRow | None
) -> list[FileFacts]:
    found = mapped(row) if row else []
    if not found:
        return []
    files = {(f.object, f.path) for m in found for f in m.impact.files}
    files |= {
        (s.ref.partition(":")[0], path_of(s.ref))
        for m in found
        for s in m.impact.symbols
    }
    facts = await graph.impact_facts(
        session,
        cr.project_id,
        paths=sorted({path for _, path in files}),
        symbol_ids=chosen_ids(found),
    )
    return [f for f in facts if (f.object, f.path) in files]


def department_ref(
    bundle: Bundle, department_id: uuid.UUID | None
) -> DepartmentRef | None:
    found = bundle.departments.get(department_id) if department_id else None
    return DepartmentRef(id=found.id, name=found.name) if found else None


def may_sign(bundle: Bundle, person: uuid.UUID) -> tuple[dict[uuid.UUID, Via], bool]:
    """The contract's signer departments ``person`` may sign for, each with how:
    ``sign_off`` when they sign off for it in the project (the requester included),
    ``assignment`` when they were assigned one of its questions on this CR and are still
    in it; and whether they sign as tagged (ADR 0014 §4)."""
    row, member = bundle.contract, bundle.people.get(person)
    if row is None or member is None or not member.departments:
        return {}, False
    mine_q = {q.department_id for q in bundle.questions if q.assignee_id == person}
    via: dict[uuid.UUID, Via] = {
        d: "sign_off" if d in member.signs_off else "assignment"
        for d in row.signer_departments
        if d in member.signs_off
        or (d in mine_q and d in member.departments)  # an assignee still in it
    }
    return via, person in row.signer_people


def person_ref(person: Person) -> PersonRef:
    return PersonRef(id=person.id, display_name=person.display_name)


def ref(bundle: Bundle, person_id: uuid.UUID | None) -> PersonRef | None:
    person = bundle.people.get(person_id) if person_id else None
    return person_ref(person) if person else None


def current(answers: Sequence[AnswerRow]) -> dict[uuid.UUID, AnswerRow]:
    """Each person's latest answer."""
    return {answer.person_id: answer for answer in answers}


def waits_on_owner(question: QuestionRow, owner: uuid.UUID) -> bool:
    """Still the requester's to answer or pass on: proposed, or routed or asked to them
    alone."""
    return question.status == "proposed" or (
        question.status in ASKABLE and question.routed_to == [owner]
    )


def may_answer(
    question: QuestionRow,
    owner: uuid.UUID,
    person: Member,
    mentioned: Collection[uuid.UUID] = (),
) -> bool:
    """The requester always. Anyone else only once it no longer waits on the requester
    (proposed, or routed to them alone: requester-first, ADR 0010 §2): a sign-off
    person of its department in the project, its assignee or a person the composer
    ``mentioned`` it is routed to while still in that department, or, for a question
    with no department, someone it was routed to before ADR 0014 (stored routing
    stands)."""
    if person.id == owner:
        return True
    if waits_on_owner(question, owner):
        return False
    department = question.department_id
    if department is None:
        return person.id in question.routed_to
    routed = person.id in mentioned and person.id in question.routed_to
    assigned = (person.id == question.assignee_id or routed) and (
        department in person.departments
    )
    return department in person.signs_off or assigned


def answers_for(bundle: Bundle, question: QuestionRow, caller: uuid.UUID) -> bool:
    """``may_answer`` for a caller of this CR: the requester, or a business user of its
    project (anyone else answers nothing). The one rule For you, the inbox and the
    department cards share with the answer route."""
    if caller == bundle.cr.owner_id:
        return True
    member = bundle.people.get(caller)
    return member is not None and may_answer(
        question, bundle.cr.owner_id, member, bundle.cr.auto_route_people
    )


def _in(bundle: Bundle, person: uuid.UUID, department: uuid.UUID) -> bool:
    member = bundle.people.get(person)
    return member is not None and department in member.departments


def stale_route(bundle: Bundle, question: QuestionRow) -> bool:
    """Routed to people who no longer hold it: its assignee left its department or
    the project, or, unassigned, everyone it went to as the composer's mentions did.
    Theirs gives no authority, so its department's sign-off
    people hold it again."""
    department, assignee = question.department_id, question.assignee_id
    if department is None:
        return False
    if assignee is not None:
        return not _in(bundle, assignee, department)
    routed = set(question.routed_to)
    return (
        bool(routed)
        and routed <= set(bundle.cr.auto_route_people)
        and not any(_in(bundle, p, department) for p in routed)
    )


def mentionable(
    question: QuestionRow, owner: uuid.UUID, owner_signs: Collection[uuid.UUID]
) -> bool:
    """A mention of its department asks it (ADR 0010 §2): it waits on the requester,
    it is a department's (not the requester's own question), and they don't sign off
    for that department."""
    department = question.department_id
    return (
        waits_on_owner(question, owner)
        and department is not None
        and department not in owner_signs
    )


def actor(bundle: Bundle, raw: str) -> Actor:
    kind, _, rest = raw.partition(":")
    if kind == "agent":
        name, _, version = rest.partition("@")
        return Actor(kind="agent", id=raw, name=name, role=version or None)
    person = bundle.people.get(uuid.UUID(rest))
    if person is None:
        return Actor(kind="person", id=rest, name="Someone", role=None)
    owner = person.id == bundle.cr.owner_id
    first = next(iter(person.departments), None)
    named = bundle.departments.get(first) if first else None
    role = "requirement owner" if owner else (named.name if named else None)
    return Actor(kind="person", id=rest, name=person.display_name, role=role)


def badge(risk: RiskRow | None) -> RiskBadge | None:
    if risk is None:
        return None
    level: Label = risk.level  # pyright: ignore[reportAssignmentType]
    return RiskBadge(
        level=LABELS.index(level) + 1,
        label=level,
        phase="final" if risk.phase == "final" else "provisional",
    )


def open_answers(bundle: Bundle) -> int:
    return sum(
        q.status not in SETTLED and not q.key.startswith(CODE_KEY)
        for q in bundle.questions
    )


def reporting_fact(facts: Mapping[str, JsonValue]) -> JsonValue:
    """The ``financial_reporting`` fact as stored: ``commission_expense`` on a CR LOGIQ
    read before 0.10.0 (no migration; one Clarifier run writes all four facts)."""
    return facts.get("financial_reporting", facts.get("commission_expense"))


def evidence(bundle: Bundle) -> Evidence:
    """The risk evidence: LOGIQ's change type and cited facts, and the open answers."""
    raw = bundle.cr.facts

    def fact(item: JsonValue) -> Fact:
        return (
            Fact.model_validate(item) if isinstance(item, dict) else Fact(value=False)
        )

    snap = snapshot(bundle.explorations)
    change: ChangeType = "unknown"
    for known in CHANGE_TYPES:
        if known == bundle.cr.change_type:
            change = known
    return Evidence(
        change_type=change,
        employee_pay=fact(raw.get("employee_pay")),
        financial_reporting=fact(reporting_fact(raw)),
        customer_visible=fact(raw.get("customer_visible")),
        sensitive_attribute=fact(raw.get("sensitive_attribute")),
        open_answers=open_answers(bundle),
        open_answer_bounds=_bounds(bundle.settings, "open_answers", OPEN_ANSWER_BOUNDS),
        failed_reads=failed_reads(snap),
        code=code_evidence(snap, bundle.facts),
        code_bounds={
            name: _bounds(bundle.settings, name, default)
            for name, default in CODE_BOUNDS.items()
        },
    )


def _bounds(settings: Mapping[str, JsonValue], name: str, default: Bounds) -> Bounds:
    """``org.settings["risk_thresholds"][name]``: four rising upper bounds for scores
    1 to 4 (03 §2.2), or the defaults."""
    thresholds = settings.get("risk_thresholds")
    raw = thresholds.get(name) if isinstance(thresholds, dict) else None
    if isinstance(raw, list) and len(raw) == 4 and all(isinstance(n, int) for n in raw):
        a, b, c, d = (int(str(n)) for n in raw)
        if a <= b <= c <= d:
            return a, b, c, d
    return default
