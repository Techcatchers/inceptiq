"""Who a CR involved, read from its bundle (ADR 0014 §4, §5): the requester's mentions
and tags, the questions' departments, the departments the fired floors matched, and
the RACI built from them (``raci.involvement``). The People tab, sign-off and the
signer set all read it. Pure: no I/O."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from core.cr.bundle import Bundle, evidence, label
from core.cr.members import holders
from core.cr.snapshot import code_owners, snapshot
from core.db.cr_rows import QuestionRow
from core.risk.raci import Asked, Crew, Involvement, involvement
from core.risk.routing import Dept
from core.risk.rubric import Assessment, assess


@dataclass(frozen=True)
class Mention:
    """One entry of a reply's ``data.mentions``: ``{department_id | person_id, asked}``
    since ADR 0014, ``{roles, asked}`` before it."""

    department_id: uuid.UUID | None
    person_id: uuid.UUID | None
    roles: list[str]
    asked: list[str]
    """The IDs of the questions the mention asked or assigned."""


def _texts(value: JsonValue) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def as_id(value: JsonValue) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if isinstance(value, str) else None
    except ValueError:
        return None


def mentioned(value: JsonValue) -> list[Mention]:
    items = value if isinstance(value, list) else []
    return [
        Mention(
            department_id=as_id(m.get("department_id")),
            person_id=as_id(m.get("person_id")),
            roles=_texts(m.get("roles")),
            asked=_texts(m.get("asked")),
        )
        for m in items
        if isinstance(m, dict)
    ]


def mentions(bundle: Bundle) -> list[Mention]:
    """Every mention in the requester's replies, oldest first."""
    return [
        m
        for e in bundle.events
        if e.type == "message"
        for m in mentioned(e.data.get("mentions"))
    ]


def tagged(bundle: Bundle) -> list[uuid.UUID]:
    """The people the requester tagged: in the composer, in a reply, or from a
    question card's Ask (brought in, or assigned a question by the tag); never her
    Assign as a sign-off person."""
    found = list(bundle.cr.auto_route_people)
    found += [m.person_id for m in mentions(bundle) if m.person_id]
    found += [
        p
        for e in bundle.events
        if (e.type == "department_asked" and (p := as_id(e.data.get("person_id"))))
        or (
            e.type == "question_assigned"
            and e.data.get("tagged") is True
            and (p := as_id(e.data.get("assignee")))
        )
    ]
    return list(dict.fromkeys(found))


def project_departments(bundle: Bundle) -> list[Dept]:
    """The project's departments: each held by one of its business users, by name."""
    held = {d for p in bundle.people.values() for d in p.departments}
    found = [bundle.departments[d] for d in held if d in bundle.departments]
    return [
        Dept(id=d.id, name=d.name) for d in sorted(found, key=lambda d: d.name.lower())
    ]


def _kind(q: QuestionRow) -> str:
    """``proposed``: with the requester, its department only suggested (ADR 0010 §7)."""
    return q.status if q.status in {"stated", "proposed"} else "asked"


def involved(bundle: Bundle, assessment: Assessment | None) -> list[Involvement]:
    """The RACI at ``assessment`` (the CR's own when ``None`` and it has a risk row)."""
    if assessment is None and bundle.risk:
        assessment = assess(evidence(bundle))
    logins = {p.id: p.login for p in bundle.people.values()}
    crew = Crew(
        members=tuple(holders(list(bundle.people.values()))),
        departments=tuple(project_departments(bundle)),
        floor_departments={a: p.department for a, p in bundle.areas.items()},
        owners=tuple(code_owners(snapshot(bundle.explorations), bundle.facts, logins)),
        mentioned=tuple(m.department_id for m in mentions(bundle) if m.department_id),
        tagged=tuple(tagged(bundle)),
        named={d.id: Dept(id=d.id, name=d.name) for d in bundle.departments.values()},
    )
    asked = [
        Asked(
            label=label(q),
            department=q.department_id,
            routed_to=tuple(q.routed_to),
            answered=q.status in {"confirmed", "reused"},
            kind=_kind(q),  # pyright: ignore[reportArgumentType] - asked, proposed or stated
        )
        for q in bundle.questions
    ]
    return involvement(bundle.cr.owner_id, crew, asked, assessment)


def signing_departments(rows: Sequence[Involvement]) -> list[uuid.UUID]:
    """The involved departments, each once, in order."""
    found = [
        r.department.id
        for r in rows
        if r.kind == "department" and r.involved and r.department
    ]
    return list(dict.fromkeys(found))


def involves(rows: Sequence[Involvement], person: uuid.UUID) -> bool:
    """Whether ``rows`` (``involved``'s) involve ``person`` other than as the requester:
    a department member, a tagged person or a code owner the People tab lists as
    involved (Requests' Involved list)."""
    return any(
        i.person == person and i.involved and i.kind != "requirement-owner"
        for i in rows
    )
