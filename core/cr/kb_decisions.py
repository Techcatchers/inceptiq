"""The org's decisions in the Knowledge base (ADR 0017 §2, §5): the list, one
decision's history and holders, and an admin's retire or supersede. In the CR loop's
layer: holders are CRs, and a supersede checks scopes with ``routing.overlaps``.

A retired decision is never reused by a new question (``routing.reuse`` reuses only
``confirmed``) and stays in force on the CRs that hold it (``IN_FORCE``)."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, JsonValue, StringConstraints, TypeAdapter

from core.cr.answers import Refused
from core.cr.question_states import DONE
from core.cr.schemas import DepartmentRef, PersonRef, Schema
from core.db import Session
from core.db.cr_rows import DecisionEventRow, DecisionRow
from core.db.kb_rows import Holder, ListedDecision
from core.db.repos import decisions, profile
from core.knowledge import browse, ledger
from core.risk.routing import overlaps

type KbDecisionStatus = Literal[
    "confirmed", "disputed", "stated", "superseded", "retired"
]
_AFTER = TypeAdapter(tuple[datetime, str])
Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class ProjectRef(Schema):
    id: uuid.UUID
    name: str


class KbDecisionRow(Schema):
    id: str
    key: str
    scope: dict[str, JsonValue]
    value: str
    status: KbDecisionStatus
    department: DepartmentRef | None
    by: PersonRef | None
    at: AwareDatetime
    valid_until: AwareDatetime | None
    cr: str | None
    """The CR that decided it; a seeded one names a CR from before INCEPTIQ."""
    project: ProjectRef | None
    """The deciding CR's project; null when that CR isn't stored."""
    reuses: int
    """Questions of other CRs that reuse it."""
    superseded_by: str | None


class KbDecisionPage(Schema):
    items: list[KbDecisionRow]
    total: int
    next_cursor: str | None


class DecidedOn(Schema):
    cr: str
    question_id: str
    label: str
    """``D3``."""


class ReusedBy(Schema):
    cr: str
    title: str
    question_id: str
    label: str
    at: AwareDatetime
    cr_status: str


class KbDecisionEvent(Schema):
    type: str
    by: PersonRef | None
    at: AwareDatetime
    reason: str
    superseded_by: str | None


class KbDecision(Schema):
    decision: KbDecisionRow
    given_against: dict[str, JsonValue]
    rules: JsonValue | None
    decided_on: DecidedOn | None
    reused_by: list[ReusedBy]
    holders_open: list[str]
    """CRs before approved for development that hold it: they keep it."""
    on_key: list[KbDecisionRow]
    """Every decision on its key, newest first, itself included."""
    events: list[KbDecisionEvent]


class RetireIn(Schema):
    reason: Reason
    superseded_by: str | None = None
    """A later confirmed decision on the same key, with an overlapping scope."""


def _row(found: ListedDecision) -> KbDecisionRow:
    d = found.decision
    department = (
        DepartmentRef(id=d.department_id, name=found.department_name)
        if d.department_id and found.department_name
        else None
    )
    by = (
        PersonRef(id=d.decided_by, display_name=found.by_name)
        if d.decided_by and found.by_name
        else None
    )
    project = (
        ProjectRef(id=found.project_id, name=found.project_name)
        if found.project_id and found.project_name
        else None
    )
    return KbDecisionRow(
        id=d.id,
        key=d.key,
        scope=d.scope,
        value=d.value,
        status=d.status,  # pyright: ignore[reportArgumentType] - validated here
        department=department,
        by=by,
        at=d.decided_at,
        valid_until=d.valid_until,
        cr=d.cr_id,
        project=project,
        reuses=found.reuses,
        superseded_by=d.superseded_by,
    )


async def page(  # noqa: PLR0913 - the page's filters, by name
    session: Session,
    org_id: uuid.UUID,
    *,
    q: str | None,
    statuses: list[str],
    project_id: uuid.UUID | None,
    cursor: str | None,
    limit: int,
) -> KbDecisionPage:
    """Raises: browse.BadCursorError: a cursor this list didn't give."""
    after = browse.decode(cursor, _AFTER) if cursor else None
    found, total, more = await decisions.page(
        session,
        org_id,
        q=q,
        statuses=statuses,
        project_id=project_id,
        after=after,
        limit=limit,
    )
    last = found[-1].decision if found and more else None
    return KbDecisionPage(
        items=[_row(f) for f in found],
        total=total,
        next_cursor=browse.encode(last.decided_at.isoformat(), last.id)
        if last
        else None,
    )


def _label(holder: Holder) -> str:
    return f"D{holder.seq}"


def _event(event: DecisionEventRow, names: dict[uuid.UUID, str]) -> KbDecisionEvent:
    by = event.data.get("superseded_by")
    name = names.get(event.actor)
    return KbDecisionEvent(
        type=event.type,
        by=PersonRef(id=event.actor, display_name=name) if name else None,
        at=event.at,
        reason=event.reason,
        superseded_by=by if isinstance(by, str) else None,
    )


def _open(held: list[Holder]) -> list[str]:
    return sorted({h.cr_id for h in held if h.cr_status not in DONE})


async def detail(
    session: Session, org_id: uuid.UUID, decision_id: str
) -> KbDecision | None:
    rows = await decisions.listed(session, org_id, [decision_id])
    if not rows:
        return None
    found = rows[0]
    d = found.decision
    held = await decisions.holders(session, d.id)
    own = await decisions.deciding_question(session, d)
    names = {p.id: p.display_name for p in await profile.list_people(session, org_id)}
    return KbDecision(
        decision=_row(found),
        given_against=d.given_against,
        rules=d.rules,
        decided_on=DecidedOn(
            cr=own.cr_id, question_id=own.question_id, label=_label(own)
        )
        if own
        else None,
        reused_by=[
            ReusedBy(
                cr=h.cr_id,
                title=h.title,
                question_id=h.question_id,
                label=_label(h),
                at=h.at,
                cr_status=h.cr_status,
            )
            for h in held
            if h.cr_id != d.cr_id
        ],
        holders_open=_open(held),
        on_key=[_row(f) for f in await decisions.listed(session, org_id, key=d.key)],
        events=[_event(e, names) for e in await decisions.events(session, [d.id])],
    )


async def _replacement(
    session: Session, org_id: uuid.UUID, old: DecisionRow, new_id: str
) -> None:
    """Raises: Refused: 422, ``new_id`` can't supersede ``old`` (ADR 0017 §5)."""
    rows = await decisions.listed(session, org_id, [new_id])
    found = rows[0].decision if rows else None
    if found is None or found.id == old.id:
        raise Refused(422, f"No such decision to supersede it: {new_id}")
    if found.key != old.key:
        raise Refused(422, f"{new_id} decides another key")
    if found.status != "confirmed":
        raise Refused(422, f"{new_id} isn't confirmed")
    if found.valid_until is not None and found.valid_until <= datetime.now(UTC):
        raise Refused(422, f"{new_id} has expired")  # it would never be reused
    if found.decided_at <= old.decided_at:
        raise Refused(422, f"{new_id} was decided before {old.id}")
    if not overlaps(found.scope, old.scope):
        raise Refused(422, f"{new_id}'s scope doesn't overlap {old.id}'s")


def _refusal(decision: DecisionRow) -> Refused | None:
    """Why it can't be retired, if it can't: only a ``confirmed`` decision is
    retired (ADR 0017 §5). A disputed one isn't in force anywhere, and retiring it
    would put the contested value back in force (``IN_FORCE`` holds ``retired``)."""
    if decision.status == "superseded":
        by = f" by {decision.superseded_by}" if decision.superseded_by else ""
        return Refused(409, f"Already superseded{by}")
    if decision.status == "stated":
        return Refused(
            409, "A stated answer isn't reused, so there's nothing to retire"
        )
    if decision.status == "disputed":
        return Refused(409, f"Settle the dispute first: {decision.id} is disputed")
    if decision.status not in {"confirmed", "retired"}:
        return Refused(409, f"{decision.id} is {decision.status}: it can't be retired")
    return None


async def retire(
    session: Session,
    org_id: uuid.UUID,
    decision_id: str,
    *,
    actor: uuid.UUID,
    body: RetireIn,
) -> tuple[KbDecision, bool]:
    """Retire or supersede a confirmed decision, idempotently, in one transaction
    holding its row (the caller commits, then logs ``decision.retired`` when it
    changed). Already retired: answered unchanged, no new event. Returns the
    decision and whether this call retired it.

    Raises:
        Refused: 404 no such decision; 409 superseded by an answer, stated or
            disputed; 422 a replacement that can't supersede it.
    """
    locked = await decisions.lock(session, org_id, decision_id)
    if locked is None:
        raise Refused(404, "No such decision")
    if (refused := _refusal(locked)) is not None:
        raise refused
    changed = locked.status == "confirmed"
    if changed:
        if body.superseded_by is not None:
            await _replacement(session, org_id, locked, body.superseded_by)
        await ledger.retire(
            session,
            org_id=org_id,
            decision_id=locked.id,
            actor=actor,
            reason=body.reason,
            superseded_by=body.superseded_by,
        )
    found = await detail(session, org_id, decision_id)
    assert found is not None  # noqa: S101 - locked above, in this transaction
    return found, changed
