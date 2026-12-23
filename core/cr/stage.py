"""A CR's stage and its next step:
where the request is among Understand, Simulate,
Approve and Contract, in the caller's terms, and the one button that moves it on.

``stage_of`` is pure, a ``Bundle`` and the caller in. Its 19 rows run in order and the
first match wins: archived (1), closed (2 to 4), LOGIQ stopped, running or failed (5
to 7), here; the questions, PROTOLAB and the approval (8 to 14, and 9a and 14a) in
``stage_rows``; LOGIQ unsure (9b), here; the contract (15 to 19) in
``stage_contract``. The fallback is only what none of them names (
no "At <Step>"). The button follows routing and signing
only: no app role counts, except ``may_steer`` (the owner or an admin) for Stop, Try
again, Edit and Run again, as today. ``detail`` never holds a time: the web adds
``since``. PACTIQ's "building" is the web's, while its own Approve is in flight."""

import uuid

from core.cr import simulate
from core.cr.bundle import Bundle, actor
from core.cr.question_states import SETTLED
from core.cr.reread_limits import MAX_REREADS, capped
from core.cr.run_state import TRIGGERS, exploring, may_steer, run_of
from core.cr.schemas import CrStage, StageAction, StageStep
from core.cr.snapshot import systems
from core.cr.stage_base import Ctx, button, make, on_owner
from core.cr.stage_contract import contract, done, stale, unheld
from core.cr.stage_rows import approve, held, questions, simulation
from core.cr.stage_words import LOGIQ_WHY, STEP_NAMES, and_list, mmss, name_of, why
from core.db.cr_rows import EventRow

CLOSED = frozenset({"withdrawn", "rejected", "superseded"})


def _moved_to(bundle: Bundle, status: str) -> EventRow | None:
    return next(
        (
            e
            for e in reversed(bundle.events)
            if e.type == "status_changed" and e.to_status == status
        ),
        None,
    )


def reached(ctx: Ctx) -> StageStep:
    """The last step a closed CR reached."""
    bundle = ctx.bundle
    kinds = {e.type for e in bundle.events}
    if bundle.contract is not None or "contract_built" in kinds:
        return "contract"
    if "behaviour_approved" in kinds or ctx.approvable is not None:
        return "approve"
    if bundle.newest is not None or _moved_to(bundle, "in_business_review"):
        return "simulate"
    return "understand"


def _actor_name(ctx: Ctx, event: EventRow) -> str:
    kind, _, rest = event.actor.partition(":")
    if kind == "person":
        return name_of(ctx.bundle, uuid.UUID(rest), ctx.caller)
    return actor(ctx.bundle, event.actor).name


def _rejected_by(ctx: Ctx, event: EventRow) -> str:
    """The department of the person who rejected it, when exactly one of theirs is on
    the CR (a signer, or a question's); else their name."""
    b = ctx.bundle
    kind, _, rest = event.actor.partition(":")
    member = b.people.get(uuid.UUID(rest)) if kind == "person" else None
    on_cr = {q.department_id for q in b.questions} | set(
        b.contract.signer_departments if b.contract else []
    )
    mine = [d for d in (member.departments if member else []) if d in on_cr]
    if len(mine) == 1 and (named := b.departments.get(mine[0])):
        return named.name
    return _actor_name(ctx, event)


def _closed(ctx: Ctx) -> CrStage | None:
    """Rows 2 to 4: withdrawn, rejected or superseded."""
    status = ctx.bundle.cr.status
    if status not in CLOSED:
        return None
    event = _moved_to(ctx.bundle, status)
    step, since = reached(ctx), ctx.bundle.cr.status_at
    said = f"“{event.reason}”" if event and event.reason else None
    if status == "withdrawn":
        who = _actor_name(ctx, event) if event else "someone"
        return make(step, "stopped", f"Withdrawn by {who}", detail=said, since=since)
    if status == "rejected":
        by = _rejected_by(ctx, event) if event else "someone"
        name = actor(ctx.bundle, event.actor).name if event else None
        detail = f"{name}: {said}" if name and said else said
        return make(
            step,
            "stopped",
            f"Rejected by {by}",
            detail=detail,
            since=since,
            mark="rejected",
        )
    other = event.data.get("superseded_by") if event else None
    if isinstance(other, str) and other.startswith("CR-"):
        return make(
            step,
            "stopped",
            f"Replaced by {other}",
            detail=said,
            since=since,
            action=button(f"Open {other}", at=f"cr:{other}"),
        )
    return make(step, "stopped", "Replaced", detail=said, since=since)


def _by_archive(bundle: Bundle) -> EventRow | None:
    """The unarchive after an archive that stopped LOGIQ's latest cancelled run."""
    cancel = next(
        (e for e in reversed(bundle.events) if e.type == "run_cancelled"), None
    )
    if cancel is None:
        return None
    after = [e for e in bundle.events if e.id > cancel.id]
    archived = next((e for e in after if e.type == "archived"), None)
    if archived is None or not archived.data.get("stopped"):
        return None
    return next((e for e in after if e.type == "unarchived"), None)


def _run_buttons(
    ctx: Ctx, *, again_first: bool
) -> tuple[StageAction | None, StageAction | None]:
    """Edit request and Run again as written, the first one primary: Edit first
    unless ``again_first`` or the edit is locked."""
    edit = button("Edit request", "edit") if ctx.run.can_edit else None
    again = (
        button("Run again as written", "run_again") if ctx.run.can_run_again else None
    )
    first, second = (again, edit) if again_first or edit is None else (edit, again)
    if first is not None:
        first = first.model_copy(update={"primary": True})
    return first, second


def _on_hold(ctx: Ctx) -> CrStage | None:
    """Row 5: LOGIQ stopped (on hold, or its run cancelled)."""
    b, run = ctx.bundle, ctx.run
    if b.cr.status != "on_hold" and run.state != "cancelled":
        return None
    stamp = run.cancelled
    owner = name_of(b, b.cr.owner_id, ctx.caller)
    back = _by_archive(b)
    label, detail, since = "On hold", None, b.cr.status_at
    if stamp is not None:
        who = "you" if stamp.by.id == ctx.caller else stamp.by.display_name
        label, since = f"On hold: {who} stopped LOGIQ", stamp.at
        detail = "nothing more is spent"
        if run.started_at is not None:
            elapsed = (stamp.at - run.started_at).total_seconds()
            detail = f"after {mmss(elapsed)} · {detail}"
    if back is not None:
        label = f"LOGIQ stopped when {owner} archived this"
    if not ctx.steer:
        detail = f"It runs again when {b.owner.display_name} runs it"
    action, secondary = _run_buttons(ctx, again_first=back is not None)
    return make(
        "understand",
        "stopped",
        label,
        detail=detail,
        since=since,
        action=action,
        secondary=secondary,
        mark="stopped_run",
        waits=on_owner(ctx),
    )


def _explore_detail(ctx: Ctx) -> str:
    b = ctx.bundle
    row = exploring(b)
    synced = [s.object for s in (systems(row) if row else []) if s.state == "done"]
    answered = sum(q.status in SETTLED for q in b.questions)
    parts = [f"{and_list(synced)} synced"] if synced else []
    parts.append(f"{answered} of {len(b.questions)} answers in so far")
    return " · ".join(parts)


def _running(ctx: Ctx) -> CrStage | None:
    """Row 6: LOGIQ understands or explores."""
    run = ctx.run
    if run.state != "running":
        return None
    if run.stage == "explore":
        label, detail = "LOGIQ is reading the code", _explore_detail(ctx)
    elif run.rereading:
        whose = "your" if ctx.owner else f"{ctx.bundle.owner.display_name}'s"
        label, detail = f"LOGIQ is reading {whose} reply", None
    else:
        label = "LOGIQ is reading the request"
        detail = "it asks whoever decides once it's done"
    stop = button("Stop LOGIQ", "stop") if run.can_cancel else None
    return make(
        "understand",
        "running",
        label,
        detail=detail,
        since=run.started_at,
        agent="LOGIQ",
        action=stop,
    )


def _failed(ctx: Ctx) -> CrStage | None:
    """Row 7: LOGIQ's run didn't finish."""
    b, run = ctx.bundle, ctx.run
    if run.state != "failed":
        return None
    what = "the code" if run.stage == "explore" else "the request"
    tail = "nothing is lost" if ctx.owner else f"{b.owner.display_name} can try again"
    explored = exploring(b)
    ended = explored.ended_at if explored else (b.run.ended_at if b.run else None)
    retry = button("Try again", "retry", primary=True) if ctx.steer else None
    edit = button("Edit request", "edit") if ctx.steer and run.can_edit else None
    return make(
        "understand",
        "failed",
        f"LOGIQ didn't finish reading {what}",
        detail=f"{why(LOGIQ_WHY, run.error_kind)} · {tail}",
        since=ended,
        action=retry,
        secondary=edit,
        waits=on_owner(ctx),
    )


def _unsure(ctx: Ctx) -> CrStage | None:
    """Row 9b: waiting on clarification with no blocking question open, so LOGIQ's
    reading blocked it itself (``understand._blocked``): it couldn't tell the kind of
    change, or the reading didn't pass its checks. An owner reply re-reads it
    (``reread.triggers``) until ``MAX_REREADS`` since the last edit; past it a reply is
    only stored. Edit request goes to whoever ``run.can_edit`` (the owner or an
    admin), primary for the owner only: it's the requester's turn, so it groups under
    needs-you for them alone (routing, never an app role)."""
    b = ctx.bundle
    if b.cr.status not in TRIGGERS or any(
        q.blocking and q.status not in SETTLED for q in b.questions
    ):
        return None
    label = "LOGIQ can't tell what kind of change this is"
    if b.run is not None and b.run.outcome == "schema_invalid":
        label = "LOGIQ couldn't make a valid reading of the request"
    edit = (
        button("Edit request", "edit", primary=ctx.owner) if ctx.run.can_edit else None
    )
    if capped(b.events):
        detail = (
            f"LOGIQ has read it again {MAX_REREADS} times, so replies are kept but"
            " not read"
        )
    elif ctx.owner:
        detail = "Reply with what should change and LOGIQ reads it again"
    else:
        detail = f"{ctx.owner_name} can reply to say what should change"
    return make(
        "understand",
        "action" if ctx.owner else "waiting",
        label,
        detail=detail,
        since=b.cr.status_at,
        agent="LOGIQ" if ctx.owner else None,
        action=edit,
        waits=on_owner(ctx),
    )


def _fallback(ctx: Ctx) -> CrStage:
    """No row matched: LOGIQ is queued (between stages), or nothing waits on anyone."""
    status = ctx.bundle.cr.status
    if status in {"received", "reopened", "understanding"}:
        return make(
            "understand", "running", "LOGIQ is reading the request", agent="LOGIQ"
        )
    if status in {"ready_to_explore", "exploring", "impact_mapped", "risk_assessed"}:
        return make("understand", "running", "LOGIQ is reading the code", agent="LOGIQ")
    step = reached(ctx)
    return make(
        step,
        "waiting",
        f"Nothing is waiting on anyone at {STEP_NAMES[step]}",
        since=ctx.bundle.cr.status_at,
    )


def _live(ctx: Ctx) -> CrStage:
    for row in (
        _closed,
        _on_hold,
        _running,
        _failed,
        questions,
        held,
        _unsure,
        simulation,
        unheld,
        stale,
        approve,
        contract,
        done,
    ):
        found = row(ctx)
        if found is not None:
            return found
    return _fallback(ctx)


def _archived(ctx: Ctx) -> CrStage:
    """Row 1: archived, at the step it was at."""
    b = ctx.bundle
    step = _live(ctx).step
    by = name_of(b, b.cr.archived_by, ctx.caller)
    unarchive = button("Unarchive", "unarchive") if ctx.owner else None
    return make(
        step,
        "stopped",
        f"Archived by {by}",
        detail=f"Nothing runs or asks while it's archived · it was at {STEP_NAMES[step]}",
        since=b.cr.archived_at,
        action=unarchive,
    )


def stage_of(bundle: Bundle, caller: uuid.UUID) -> CrStage:
    """The CR's stage as ``caller`` sees it."""
    ctx = Ctx(
        bundle,
        caller,
        run_of(bundle, caller),
        may_steer(bundle, caller),
        simulate.approvable(bundle),
    )
    if bundle.cr.archived_at is not None:
        return _archived(ctx)
    return _live(ctx)
