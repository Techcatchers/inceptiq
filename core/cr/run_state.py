"""The header's run (ADR 0004 §7, ADR 0008 §6): which stage ran, how it stands, who
stopped or edited it, and what the caller may do about it. Pure: a ``Bundle`` in,
nothing written."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from core.cr.bundle import Bundle, ref
from core.cr.schemas import Run, Stamp
from core.cr.snapshot import link, snapshot
from core.db.cr_rows import EventRow, ExplorationRow

TRIGGERS = frozenset({"needs_clarification", "awaiting_answers"})
"""An owner reply in these statuses re-reads the request (ADR 0008 §1); the owner or
an admin may edit it here too, LOGIQ idle."""
IN_RUN = frozenset({"received", "understanding", "reopened"})
"""A run is open or about to start: it reads an owner reply without a re-read."""

CANCELLED = "cancelled_by_user"
"""The ``error_kind`` of a run the owner or an admin cancelled (ADR 0008 §6)."""


def exploring(bundle: Bundle) -> ExplorationRow | None:
    """The latest exploration, when it is the CR's current stage: it started after
    LOGIQ's understand run (a Retry of that run opens a newer one). The Explorer's own
    runs are always closed and linked to their exploration."""
    if not bundle.explorations:
        return None
    latest, run = bundle.explorations[0], bundle.run
    explorer = {e.agent_run_id for e in bundle.explorations}
    if run is None or run.id in explorer or run.started_at <= latest.started_at:
        return latest
    return None


def may_steer(bundle: Bundle, caller: uuid.UUID | None) -> bool:
    """The requirement owner or an org admin: who may stop, edit or re-run a CR."""
    if caller is None:
        return False
    person = bundle.people.get(caller)
    return caller == bundle.cr.owner_id or (
        person is not None and person.app_role == "admin"
    )


def waits_for_words(bundle: Bundle) -> bool:
    """With LOGIQ idle, the request waits on its owner's words: clarification
    (``TRIGGERS``), or business review after nothing in the code linked (ADR 0016 §3,
    "Say what people should see change"). The owner or an admin may edit it then."""
    if bundle.cr.status in TRIGGERS:
        return True
    stored = link(snapshot(bundle.explorations))
    linked = stored is None or stored.state != "not_linked"
    return bundle.cr.status == "in_business_review" and not linked


def edit_locked_at(events: Sequence[EventRow]) -> datetime | None:
    """When approvals began: the first behaviour approval, or the first move to
    ``awaiting_approvals``. It never lifts."""
    return next(
        (
            e.at
            for e in sorted(events, key=lambda e: e.id)
            if e.type == "behaviour_approved" or e.to_status == "awaiting_approvals"
        ),
        None,
    )


def _stamp(bundle: Bundle, kind: str) -> Stamp | None:
    """Who wrote the latest ``kind`` event, and when."""
    event = next((e for e in reversed(bundle.events) if e.type == kind), None)
    if event is None:
        return None
    kind_, _, rest = event.actor.partition(":")
    by = ref(bundle, uuid.UUID(rest)) if kind_ == "person" else None
    return Stamp(by=by, at=event.at) if by else None


def _rereading(bundle: Bundle, edited: Stamp | None) -> bool:
    """LOGIQ's running understand stage reads its owner's reply (ADR 0008 §1): the CR
    is reopened, or understanding with reopened as its last move, after the latest
    edit (an edit reopens it too)."""
    moves = [e for e in bundle.events if e.type == "status_changed"]
    reopened = next((e for e in reversed(moves) if e.to_status == "reopened"), None)
    if edited is not None and (reopened is None or reopened.at <= edited.at):
        return False
    last = moves[-1].to_status if moves else None
    return bundle.cr.status == "reopened" or last == "reopened"


def run_of(bundle: Bundle, caller: uuid.UUID | None = None) -> Run:
    """The header's run: the understand stage's, or the explore stage's once it began,
    with what ``caller`` may do about it."""
    explored, run = exploring(bundle), bundle.run
    row = explored or run
    stage: Literal["understand", "explore"] = "explore" if explored else "understand"
    state: Literal["idle", "running", "failed", "cancelled"] = "idle"
    if row is not None and row.ended_at is None:
        state = "running"
    elif row is not None and row.outcome == "error":
        state = "cancelled" if row.error_kind == CANCELLED else "failed"
    steer = may_steer(bundle, caller) and bundle.cr.archived_at is None
    locked = edit_locked_at(bundle.events)
    edited = _stamp(bundle, "edited")
    return Run(
        stage=stage,
        state=state,
        error_kind=row.error_kind if row is not None and state != "running" else None,
        started_at=row.started_at
        if row is not None and state in {"running", "cancelled"}
        else None,
        cancelled=_stamp(bundle, "run_cancelled") if state == "cancelled" else None,
        edited=edited,
        edit_locked_at=locked,
        can_cancel=steer and state == "running",
        can_edit=steer
        and locked is None
        and (
            state in {"cancelled", "failed"}
            or (state == "idle" and waits_for_words(bundle))
        ),
        can_run_again=steer and state == "cancelled",
        rereading=state == "running"
        and stage == "understand"
        and _rereading(bundle, edited),
    )
