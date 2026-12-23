"""Who is involved in a CR, and why (PRD 03 §1.5, §3, ADR 0004 §5, ADR 0014 §4).
Computed on read; pure: no I/O.

Accountable is the requirement owner. Responsible are the code owners of the files the
change lands in (ADR 0007 §4). Consulted are the departments the CR involved: one a
question was asked of, assigned in or sent for approval (a ``proposed`` one doesn't
count, ADR 0010 §7), one whose question the requester answered (``stated``), and one
the requester mentioned; and each person the requester tagged. "By policy" is a
department a fired risk floor brought in (its area's, through LOGIQ's Matcher). Every
other department of the project is "not involved", with its reason.

An involved department signs: any one of its sign-off people, the requester too when
she is one. A tagged person signs themselves. The requirement owner approves the
intent.
"""

import uuid
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.risk.routing import Dept, Holder
from core.risk.rubric import Assessment

type Raci = Literal[
    "responsible", "accountable", "consulted", "by_policy", "not_involved"
]
type Kind = Literal["requirement-owner", "code-owner", "department", "tagged"]


class Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Asked(Value):
    label: str
    department: uuid.UUID | None
    routed_to: tuple[uuid.UUID, ...]
    answered: bool
    kind: Literal["asked", "proposed", "stated"] = "asked"
    """``proposed``: suggested to the requester, not asked; ``stated``: the department
    approves the requester's answer."""


class Involvement(Value):
    person: uuid.UUID | None
    kind: Kind
    department: Dept | None
    signs_off: bool
    """The person signs off for ``department`` in the project."""
    raci: Raci
    reason: str
    signs: bool
    """This person can sign the contract: a sign-off person of an involved department,
    or a tagged person."""
    involved: bool


class CodeOwner(Value):
    """An owner of impact-set files: a ``member`` author (``person`` set), an
    ``external_accountable`` author, or a team from CODEOWNERS."""

    kind: Literal["member", "external_accountable", "team"]
    name: str
    person: uuid.UUID | None
    paths: tuple[str, ...]


def _paths(paths: Sequence[str]) -> str:
    shown = ", ".join(paths[:3])
    return shown if len(paths) <= 3 else f"{shown} and {len(paths) - 3} more"


def _responsible(owners: Sequence[CodeOwner]) -> list[Involvement]:
    out: list[Involvement] = []
    for o in owners:
        where = _paths(o.paths)
        reason = {
            "member": f"Wrote much of {where}",
            "team": f"{o.name} owns {where}",
            "external_accountable": f"{o.name}, outside the org, is accountable for "
            f"{where}; nothing is routed to them",
        }[o.kind]
        out.append(
            Involvement(
                person=o.person,
                kind="code-owner",
                department=None,
                signs_off=False,
                raci="responsible",
                reason=reason,
                signs=False,
                involved=True,
            )
        )
    return out


class Crew(Value):
    """Who could be involved: the project's business users and departments, the
    departments the risk floors' areas matched (``None``: none matched), the code
    owners, and what the requester mentioned and tagged."""

    members: tuple[Holder, ...]
    departments: tuple[Dept, ...]
    floor_departments: Mapping[str, Dept | None] = {}
    owners: tuple[CodeOwner, ...] = ()
    mentioned: tuple[uuid.UUID, ...] = ()
    tagged: tuple[uuid.UUID, ...] = ()
    named: Mapping[uuid.UUID, Dept] = {}
    """Every department of the org, so one a question or a mention refers to is listed
    even when nobody in the project is in it (a stated answer's still signs)."""


def _labels(asked: Sequence[Asked], kind: str) -> str:
    return ", ".join(q.label for q in asked if q.kind == kind)


def _consulted(
    asked: Sequence[Asked], mentioned: Sequence[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """Each consulted department's reason: the questions asked of it, the stated
    answers it approves, and a mention."""
    by_department: dict[uuid.UUID, list[Asked]] = {}
    for question in asked:
        if question.department is not None:
            by_department.setdefault(question.department, []).append(question)
    out: dict[uuid.UUID, str] = {}
    for department in {*by_department, *mentioned}:
        mine = by_department.get(department, [])
        parts = [
            f"Asked {labels}" if (labels := _labels(mine, "asked")) else "",
            f"Approves {labels}, stated by the requester"
            if (labels := _labels(mine, "stated"))
            else "",
            "Mentioned by the requester" if department in mentioned else "",
        ]
        if reason := "; ".join(p for p in parts if p):
            out[department] = reason
    return out


def _suggested(asked: Sequence[Asked]) -> dict[uuid.UUID, str]:
    ids = {q.department for q in asked if q.kind == "proposed" and q.department}
    return {
        d: f"Suggested for {_labels([q for q in asked if q.department == d], 'proposed')}"
        "; not asked"
        for d in ids
    }


def policy(
    assessment: Assessment | None, floor_departments: Mapping[str, Dept | None]
) -> dict[uuid.UUID, str]:
    """The departments the fired floors bring in, each with the floor's reason. The
    level itself brings nobody in (ADR 0014 §4)."""
    out: dict[uuid.UUID, str] = {}
    for floor in assessment.floors if assessment else ():
        department = floor_departments.get(floor.area) if floor.area else None
        if department is not None:
            out.setdefault(department.id, floor.reason)
    return out


def _reason(
    department: uuid.UUID,
    consulted: Mapping[uuid.UUID, str],
    by_policy: Mapping[uuid.UUID, str],
    suggested: Mapping[uuid.UUID, str],
) -> tuple[str, Raci]:
    if department in consulted:
        return consulted[department], "consulted"
    if department in by_policy:
        return by_policy[department], "by_policy"
    if department in suggested:
        return suggested[department], "not_involved"
    return "No question, floor or tag names this department", "not_involved"


def _department_rows(
    department: Dept,
    raci: Raci,
    reason: str,
    members: Sequence[Holder],
    owner: uuid.UUID,
) -> list[Involvement]:
    involved = raci != "not_involved"
    people = [  # the requester only where she signs off: she signs for it (ADR 0014 §4)
        m
        for m in members
        if department.id in m.departments
        and (m.id != owner or department.id in m.signs_off)
    ]
    if not any(department.id in m.signs_off for m in people):
        reason = f"{reason}; nobody in {department.name} signs off"
    return [
        Involvement(
            person=m.id if m else None,
            kind="department",
            department=department,
            signs_off=bool(m and department.id in m.signs_off),
            raci=raci,
            reason=reason,
            signs=involved and bool(m and department.id in m.signs_off),
            involved=involved,
        )
        for m in people or [None]
    ]


def involvement(
    owner: uuid.UUID,
    crew: Crew,
    asked: Sequence[Asked],
    assessment: Assessment | None,
) -> list[Involvement]:
    """The requirement owner, the code owners, then one entry per person of each of
    the project's departments (and any other department involved), then each tagged
    person."""
    out = [
        Involvement(
            person=owner,
            kind="requirement-owner",
            department=None,
            signs_off=False,
            raci="accountable",
            reason="Raised the request. Approves the intent.",
            signs=False,
            involved=True,
        )
    ]
    out += _responsible(crew.owners)
    consulted = _consulted(asked, crew.mentioned)
    by_policy = policy(assessment, crew.floor_departments)
    suggested = _suggested(asked)
    known = {d.id: d for d in crew.departments}
    known |= {d.id: d for d in crew.floor_departments.values() if d is not None}
    referred = [q.department for q in asked if q.department] + list(crew.mentioned)
    known |= {d: crew.named[d] for d in referred if d in crew.named and d not in known}
    for department in known.values():
        reason, raci = _reason(department.id, consulted, by_policy, suggested)
        out += _department_rows(department, raci, reason, crew.members, owner)
    out += [
        Involvement(
            person=person,
            kind="tagged",
            department=None,
            signs_off=False,
            raci="consulted",
            reason="Tagged by the requester",
            signs=True,
            involved=True,
        )
        for person in dict.fromkeys(crew.tagged)
        if person != owner
    ]
    return out
