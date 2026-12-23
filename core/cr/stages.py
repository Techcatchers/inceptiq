"""The Timeline's stages and totals,
computed by code from the CR's ``status_changed`` events and its steps'
windows, never by the web.

A stage runs from one ``status_changed`` to the next. One that held under a second
(Impact mapped, Risk assessed, Ready to explore) folds into the next one's ``via``, so
the stages still tile the request's life. Its work is its overlap with the steps'
windows; the rest of a stage that waits on people is wait. Who it waits on now comes
from the reads For you uses (``asked_of.waiting_open``, ``contract_cards.unsigned``);
for a stage already left, from what the ledger kept of it.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from core.cr.asked_of import waiting_open
from core.cr.bundle import Bundle, department_ref, ref
from core.cr.contract_cards import unsigned
from core.cr.question_states import DONE
from core.cr.schema_base import PersonRef
from core.cr.schemas import DepartmentRef
from core.cr.step_schemas import (
    StageSpan,
    StageWait,
    TimelineStep,
    TimelineSteps,
    Totals,
    WaitKind,
)
from core.cr.steps import FAILED, NOTE, Window, group, merged, seconds
from core.db import Session
from core.db.cr_rows import AgentRunRow, EventRow, QuestionRow
from core.db.repos import crs, simulations
from core.lifecycle.machine import Status

UNTIMED = frozenset({"expired", "drafted"})
"""Question states with no time to place them in a stage already left."""
FOLD_S = 1.0
"""A stage held for less than this folds into the next."""
WAITS: dict[str, WaitKind] = {
    "needs_clarification": "answers",
    "awaiting_answers": "answers",
    "in_business_review": "approval",
    "awaiting_approvals": "signatures",
    "on_hold": "retry",  # stopped: the requester (or an admin) runs it again
}
"""The statuses that wait on people, and on what."""


@dataclass(frozen=True)
class _Raw:
    event: EventRow
    status: Status
    start: datetime
    end: datetime | None


def _raw(bundle: Bundle) -> list[_Raw]:
    moves = [e for e in bundle.events if e.type == "status_changed" and e.to_status]
    closed = bundle.cr.status in DONE  # approved for development ends the clock
    out: list[_Raw] = []
    for n, e in enumerate(moves):
        last = n == len(moves) - 1
        end = moves[n + 1].at if not last else e.at if closed else None
        out.append(_Raw(e, e.to_status, e.at, end))  # pyright: ignore[reportArgumentType]
    return out


def _overlap(windows: Sequence[Window], start: datetime, end: datetime) -> float:
    return sum(
        max(0.0, (min(e, end) - max(s, start)).total_seconds()) for s, e in windows
    )


def _who(
    bundle: Bundle, questions: Sequence[QuestionRow]
) -> tuple[list[PersonRef], list[DepartmentRef]]:
    """A question's department, else the people asked (``stage_rows._who``'s rule)."""
    departments = {
        d.id: d for q in questions if (d := department_ref(bundle, q.department_id))
    }
    asked = dict.fromkeys(
        p for q in questions if q.department_id not in departments for p in q.routed_to
    )
    return [p for i in asked if (p := ref(bundle, i))], list(departments.values())


def _superseded_at(bundle: Bundle) -> dict[str, datetime]:
    """When an edit closed each question it superseded (``cancel.edit``'s event)."""
    out: dict[str, datetime] = {}
    for e in bundle.events:
        ids = e.data.get("superseded") if e.type == "edited" else None
        for q in ids if isinstance(ids, list) else []:
            out.setdefault(str(q), e.at)
    return out


def _open_then(bundle: Bundle, start: datetime, end: datetime) -> list[QuestionRow]:
    """Blocking questions asked before ``end`` and still open at ``start``: not
    answered, and not closed by an edit, before it. An ``expired`` one keeps no close
    time, so it is left out rather than guessed.
    Note: a question's routing as it stands now; the ledger keeps no history of
    ``routed_to``."""
    closed = _superseded_at(bundle)
    out: list[QuestionRow] = []
    for q in bundle.questions:
        answers = bundle.answers.get(q.id, ())
        first = min(
            [a.at for a in answers] + ([closed[q.id]] if q.id in closed else []),
            default=None,
        )
        if (
            q.blocking
            and q.status not in UNTIMED
            and q.asked_at
            and q.asked_at < end
            and (not first or first > start)
        ):
            out.append(q)
    return out


def _uuid(value: object) -> uuid.UUID | None:
    """An ID from event data, or None for one that isn't: never a 500."""
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def _signed_in(
    bundle: Bundle, start: datetime, end: datetime
) -> tuple[list[PersonRef], list[DepartmentRef]]:
    """A sign-off already left: who signed in it (the ledger keeps who signed, not
    who was still waited on)."""
    people: dict[uuid.UUID, PersonRef] = {}
    departments: dict[uuid.UUID, DepartmentRef] = {}
    for e in bundle.events:
        if e.type != "contract_signed" or not start <= e.at <= end:
            continue
        ids = e.data.get("departments")
        for d in ids if isinstance(ids, list) else []:
            if found := department_ref(bundle, _uuid(d)):
                departments[found.id] = found
        kind, _, who = e.actor.partition(":")
        signer = ref(bundle, _uuid(who)) if kind == "person" else None
        if e.data.get("as_person") and signer:
            people[signer.id] = signer
    return list(people.values()), list(departments.values())


def _waiting(
    bundle: Bundle, kind: WaitKind, start: datetime, end: datetime | None
) -> StageWait:
    owner = [p for p in [ref(bundle, bundle.cr.owner_id)] if p]
    people, departments = owner, []
    if kind == "answers":
        found = waiting_open(bundle) if end is None else _open_then(bundle, start, end)
        people, departments = _who(bundle, found) if found else (owner, [])
    elif kind == "signatures" and end is None:
        left = unsigned(bundle)
        people = [u.person for u in left if u.person]
        departments = [u.department for u in left if u.department]
    elif kind == "signatures" and end is not None:
        people, departments = _signed_in(bundle, start, end)
    return StageWait(kind=kind, people=people, departments=departments)


def _stopped(
    steps: Sequence[TimelineStep],
    windows: Sequence[Window],
    start: datetime,
    end: datetime,
) -> tuple[float, str | None, bool]:
    """Time in the span after a step that didn't finish and before the next began,
    with nothing at work: the union of those windows, clamped to the span, less its
    overlap with the steps. Also the last such step's ID, and whether the span ends
    stopped."""
    stops: list[Window] = []
    last, ends = None, False
    for failed in sorted(steps, key=lambda s: s.ended_at or end):  # the last wins
        stop = failed.ended_at
        if failed.outcome not in FAILED or stop is None or not start <= stop < end:
            continue
        until = min([*(s.at for s in steps if s.at >= stop), end])
        stops.append((stop, until))
        last, ends = failed.id, until >= end
    idle = sum(
        (b - a).total_seconds() - _overlap(windows, a, b) for a, b in merged(stops)
    )
    return max(idle, 0.0), last, ends


def stages(
    bundle: Bundle, steps: Sequence[TimelineStep], now: datetime
) -> list[StageSpan]:
    """Oldest first."""
    windows = merged((s.at, s.ended_at or now) for s in steps)
    out: list[StageSpan] = []
    via: list[Status] = []
    since: datetime | None = None
    raw = _raw(bundle)
    for n, r in enumerate(raw):
        held = (r.end - r.start).total_seconds() if r.end else None
        if held is not None and held < FOLD_S and n < len(raw) - 1:
            via.append(r.status)
            since = since or r.start
            continue
        start, end = since or r.start, r.end or now
        span = (end - start).total_seconds()
        work = min(span, _overlap(windows, start, end))
        stopped, after, ends = _stopped(steps, windows, start, end)
        kind = "retry" if ends else WAITS.get(r.status)
        archived = r.end is None and bundle.cr.archived_at is not None
        kind = None if archived else kind  # nobody is asked while it's archived
        out.append(
            StageSpan(
                status=r.status,
                started_at=start,
                ended_at=r.end,
                seconds=span,
                via=via,
                work_seconds=work,
                wait_seconds=span - work if r.status in WAITS else stopped,
                stopped_seconds=stopped,
                stopped_after=after,
                waiting_on=_waiting(bundle, kind, start, r.end) if kind else None,
                archived=archived,
                event_id=r.event.id,
            )
        )
        via, since = [], None
    return out


def closed_at(spans: Sequence[StageSpan]) -> datetime | None:
    """When the clock stopped: the start of the closing statuses the CR ends in
    (approved for development, then on, or a terminal close); None while open."""
    at = None
    for s in reversed(spans):
        if s.status not in DONE:
            break
        at = s.started_at
    return at


def totals(
    spans: Sequence[StageSpan],
    steps: Sequence[TimelineStep],
    runs: Sequence[AgentRunRow],
    now: datetime,
    *,
    admin: bool,
) -> Totals:
    """``spans`` oldest first. A step that isn't timed counts whole in model time.
    Every window is cut to the request's life (first status to the close, or now),
    so a call that ran past the close never counts beyond it."""
    closed = closed_at(spans)
    first, last = (spans[0].started_at, closed or now) if spans else (now, now)
    untimed = [(s.at, s.ended_at or now) for s in steps if not s.timed]
    calls = [(r.started_at, r.ended_at or now) for r in runs if r.timed]
    clipped = [
        (max(a, first), min(b, last))
        for a, b in [*untimed, *calls]
        if a < last and b > first
    ]
    elapsed = (last - first).total_seconds()
    model = seconds(clipped)
    waiting = sum(s.wait_seconds for s in spans if s.started_at < last)
    return Totals(
        elapsed_seconds=elapsed,
        model_seconds=model,
        waiting_seconds=waiting,
        other_seconds=max(0.0, elapsed - model - waiting),
        microusd=sum(r.cost_microusd for r in runs) if admin else None,
        closed_at=closed,
    )


async def timeline(
    session: Session, bundle: Bundle, *, admin: bool, now: datetime
) -> TimelineSteps:
    """The Timeline's steps, stages and totals, for every viewer; spend for admins."""
    runs = await crs.list_runs(session, bundle.cr.id)
    explored = [e.agent_run_id for e in bundle.explorations if e.agent_run_id]
    steps = group(
        runs, await simulations.steps(session, bundle.cr.id), explored, admin=admin
    )
    spans = stages(bundle, steps, now)
    return TimelineSteps(
        steps=steps,
        stages=spans[::-1],
        totals=totals(spans, steps, runs, now, admin=admin),
        note=NOTE if admin else None,
    )
