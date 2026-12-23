"""Who answers a question, and whether it is asked at all (PRD 03 §1, 02 §6, ADR 0004
§5, ADR 0010 §1, ADR 0014 §2 and §3). Pure: no I/O.

- A question's **area** is its key's longest ``AREAS`` pattern, else its first two
  segments; LOGIQ's Matcher (``core/cr/areas.py``) picks the project's department for an
  area, and the caller passes that pick in. A rule question (``needs_authority``,
  LOGIQ's ``decides: "rule"``) is its area's department's when the Matcher picked one;
  with none (no pick, ``none``, ``ambiguous``), or an intent question (the premise
  among them), it goes to the requester (ADR 0010 decision 2).
- A requester who signs off for the department decides alone. Else the people the
  composer mentioned who are in the department get it, and nobody else.
  Else a department the CR auto-routes is asked of its **sign-off people** in
  the project (but the requester), any of whom decides; none is nobody, and the owner
  is told. Otherwise the question is proposed to the requester, naming the department.
- Don't ask twice: an exact key with an overlapping scope reuses a valid decision.
- At most ``PER_PERSON`` questions per person per round, most money at stake first.
"""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue

AREAS: Mapping[str, str] = {
    "code.author_membership.*": "code ownership: is this git author ours?",
}
"""The fixed questions' areas, each with the line LOGIQ's Matcher reads. Every other
key's area is its first two segments, in the request's own words (ADR 0014 §2, amended
23 Nov: no business domain is built in). ``# Note:`` a constant; org-editable areas
are the upgrade."""
FLOOR_AREAS: Mapping[str, str] = {
    "risk.financial_reporting": "figures reported in the financial statements",
    "risk.employee_pay": "rules that set what employees are paid, under wage law",
    "risk.sensitive_attribute": "a protected attribute such as age or gender in a"
    " targeted segment",
}
"""The risk floors' areas (ADR 0014 §4): a fired floor brings its department in."""
PER_PERSON = 5


class Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Dept(Value):
    """A department as routing names it: its ID, and its name for the reasons."""

    id: uuid.UUID
    name: str


class Holder(Value):
    """A business user of the project: the departments they're in, and those of them
    they sign off for."""

    id: uuid.UUID
    departments: frozenset[uuid.UUID] = frozenset()
    signs_off: frozenset[uuid.UUID] = frozenset()
    name: str = ""
    """Their display name, for a reason that names them."""


class Plan(Value):
    department: Dept | None
    """Whose decision it is; ``None`` is the requester's own."""
    routed_to: tuple[uuid.UUID, ...]
    reason: str
    nobody: bool
    """Nobody signs off for the department: nobody is asked, and the owner is told."""
    proposal: bool = False
    """Routed to the requester with the department suggested: ``proposed`` once asked."""


class Known(Value):
    """A decision already on file for some key."""

    id: str
    key: str
    scope: Mapping[str, JsonValue]
    status: str
    valid_until: datetime | None


type Reuse = Literal["new", "reused", "asked_again"]


def _prefix(pattern: str) -> str:
    return pattern.removesuffix("*").removesuffix(".")


def area_of(key: str) -> str:
    """The area of ``key``: its longest ``AREAS`` pattern (``code.author_membership.*``
    matches ``code.author_membership`` and ``code.author_membership.x``, never
    ``code.author_memberships``), else its first two segments."""
    matches = [
        _prefix(p)
        for p in AREAS
        if key == _prefix(p) or key.startswith(f"{_prefix(p)}.")
    ]
    return max(matches, key=len) if matches else ".".join(key.split(".")[:2])


def describe(area: str) -> str:
    """The line the Matcher reads for ``area``: its own, else its words."""
    known = {_prefix(p): line for p, line in AREAS.items()} | dict(FLOOR_AREAS)
    return known.get(area, area.replace(".", " ").replace("_", " "))


def signers(
    department: uuid.UUID, people: Iterable[Holder], owner: uuid.UUID
) -> tuple[uuid.UUID, ...]:
    """The department's sign-off people in the project, but the requester."""
    return tuple(p.id for p in people if department in p.signs_off and p.id != owner)


def _to_signers(
    key: str, department: Dept, people: Sequence[Holder], owner: uuid.UUID
) -> Plan:
    asked = signers(department.id, people, owner)
    if not asked:
        why = f"{key} is {department.name}'s, and nobody signs off for it"
        return Plan(department=department, routed_to=(), reason=why, nobody=True)
    return Plan(
        department=department,
        routed_to=asked,
        reason=f"{key} is {department.name}'s",
        nobody=False,
    )


def _signs(person: uuid.UUID, department: Dept, people: Sequence[Holder]) -> bool:
    return any(p.id == person and department.id in p.signs_off for p in people)


def _to_owner(
    key: str, department: Dept, people: Sequence[Holder], owner: uuid.UUID
) -> Plan:
    """The requester alone: with authority when they sign off for it, else a proposal."""
    holds = _signs(owner, department, people)
    reason = "the requester signs off for it" if holds else "proposed to the requester"
    return Plan(
        department=department,
        routed_to=(owner,),
        reason=f"{key} is {department.name}'s: {reason}",
        nobody=False,
        proposal=not holds,
    )


def _named(names: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _to_mentioned(
    key: str, department: Dept, people: Sequence[Holder], picked: Collection[uuid.UUID]
) -> Plan:
    found = [p for p in people if p.id in picked]
    return Plan(
        department=department,
        routed_to=tuple(p.id for p in found),
        reason=f"{key} goes to {_named([p.name for p in found])}, mentioned in the"
        " request",
        nobody=False,
    )


def plan(  # noqa: PLR0913 - routing's inputs; it stays pure
    key: str,
    needs_authority: bool,
    people: Sequence[Holder],
    owner: uuid.UUID,
    department: Dept | None,
    auto_route: Collection[uuid.UUID],
    *,
    mentioned: Collection[uuid.UUID] = (),
) -> Plan:
    """Who a new question goes to (ADR 0014 §3). ``department`` is the Matcher's pick
    for the key's area, or ``None``: with none it is the requester's. A question that
    doesn't ``needs_authority`` (intent, the premise) is the requester's even with
    every department selected. A requester signing off for it decides alone; else the
    ``mentioned`` people in the department (the composer's @mentions, the requester
    ignored) get it; else a department in ``auto_route`` goes to its sign-off people;
    else it is proposed."""
    if department is None or not needs_authority:
        why = (
            f"no department for {key}"
            if department is None
            else f"{key} is the requester's"
        )
        return Plan(department=None, routed_to=(owner,), reason=why, nobody=False)
    if _signs(owner, department, people):
        return _to_owner(key, department, people, owner)
    picked = {
        p.id
        for p in people
        if p.id in mentioned and p.id != owner and department.id in p.departments
    }
    if picked:
        return _to_mentioned(key, department, people, picked)
    if department.id in auto_route:
        return _to_signers(key, department, people, owner)
    return _to_owner(key, department, people, owner)


def again(
    key: str,
    department: Dept | None,
    routed_to: Sequence[uuid.UUID],
    people: Sequence[Holder],
    owner: uuid.UUID,
) -> Plan:
    """A held question routed again by its **stored** department and routing, never
    from its key, so a tag, an assignment or a proposal is never undone (ADR 0010 §1):
    the requester's stays theirs, a department's keeps the people it was sent to, and
    one nobody could take goes to the department's sign-off people now."""
    if department is None:
        why = f"{key} is the requester's"
        return Plan(department=None, routed_to=(owner,), reason=why, nobody=False)
    if tuple(routed_to) == (owner,):
        return _to_owner(key, department, people, owner)
    if routed_to:
        return Plan(
            department=department,
            routed_to=tuple(routed_to),
            reason=f"{key} is {department.name}'s",
            nobody=False,
        )
    return _to_signers(key, department, people, owner)


def _values(value: JsonValue) -> set[str]:
    items = value if isinstance(value, list) else [value]
    return {str(item) for item in items}


def overlaps(a: Mapping[str, JsonValue], b: Mapping[str, JsonValue]) -> bool:
    """Two scopes overlap unless some dimension both name has no value in common. A
    dimension one leaves out covers everything."""
    return all(_values(a[dim]) & _values(b[dim]) for dim in a.keys() & b.keys())


def reuse(
    key: str, scope: Mapping[str, JsonValue], known: Iterable[Known], now: datetime
) -> tuple[Reuse, Known | None]:
    """``reused`` with a valid decision on the exact key and an overlapping scope;
    ``asked_again`` (with the old one, for its history) when the only match expired or
    was superseded; otherwise ``new``. ``known`` is newest first: a ``retired`` match
    stops the search (ADR 0017 §5), so an older confirmed decision it replaced is
    never reused; a supersede's replacement is newer, so it is met first."""
    matches = [k for k in known if k.key == key and overlaps(k.scope, scope)]
    for match in matches:
        if match.status == "retired":
            return "asked_again", match
        live = match.valid_until is None or match.valid_until > now
        if match.status == "confirmed" and live:
            return "reused", match
    return ("asked_again", matches[0]) if matches else ("new", None)


class Pending(Value):
    id: str
    routed_to: tuple[uuid.UUID, ...]
    money_at_stake_cents: int
    """The spread of the options' stored engine payouts (a question asked before LOGIQ
    0.10.0 on a seeded project); 0 with no figure."""
    blocking: bool
    rank: tuple[float, float] = (0.0, 0.0)
    """From the simulation (ADR 0012 §8.7): the share of records the options change,
    then their relative spread; 0 before a run."""


def this_round(
    pending: Sequence[Pending],
    limit: int = PER_PERSON,
    asked: Mapping[uuid.UUID, int] | None = None,
) -> list[str]:
    """The questions to ask now: each person gets at most ``limit`` open at once,
    counting the ``asked`` they already have, highest rank first, then most money at
    stake, then blocking. A question is asked if any of its people has room."""
    order = sorted(
        pending,
        key=lambda q: (
            -q.rank[0],
            -q.rank[1],
            -q.money_at_stake_cents,
            not q.blocking,
            q.id,
        ),
    )
    load: dict[uuid.UUID, int] = dict(asked or {})
    chosen: list[str] = []
    for question in order:
        room = [p for p in question.routed_to if load.get(p, 0) < limit]
        if room:
            chosen.append(question.id)
            for person in room:
                load[person] = load.get(person, 0) + 1
    return chosen
