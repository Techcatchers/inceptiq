"""The CR loop's shared moves (ADR 0004 §3, §5): a status transition, and settling a CR
after its decisions change (fingerprint, card version, risk, and the next status).
Each runs inside the caller's transaction: one event row and one ``cr`` update land
together or not at all."""

import uuid
from collections import Counter
from datetime import UTC, datetime

from pydantic import JsonValue

from core.cr import (
    contract,
    coverage,
    lineage_close,
    pricing,
    ratify,
    risk_record,
    signed_view,
    signoff,
)
from core.cr.bundle import CODE_KEY, PACTIQ, Bundle, evidence, label, load
from core.cr.contract_build import contract_risk
from core.cr.members import dept, holders
from core.cr.question_states import IN_FORCE, SETTLED, WAITING
from core.db import Session
from core.db.cr_rows import ContractRow, CrRow, NewEvent
from core.db.repos import contracts, crs, departments, questions
from core.lifecycle.machine import Status, TransitionError, check, fingerprint
from core.logging import get_logger
from core.risk import routing
from core.risk.rubric import Assessment, assess

log = get_logger("core.cr")


async def move(
    session: Session,
    cr: CrRow,
    target: Status,
    *,
    actor: str,
    reason: str | None = None,
    data: dict[str, JsonValue] | None = None,
) -> CrRow:
    """``cr`` → ``target``, as one event and one status update. ``approved_for_dev``
    (the behaviour contract is signed) waits on every department's approval of a rule
    the requester stated (ADR 0010 §3): every caller routes through here.

    Raises:
        TransitionError: the table refuses it, or a stated rule isn't approved yet
            (the API answers 409).
    """
    current: Status = cr.status  # pyright: ignore[reportAssignmentType]
    try:
        check(current, target, reason)
        if target == "approved_for_dev":
            await _approved(session, cr)
    except TransitionError:
        log.warning(
            "cr.status_changed",
            cr_id=cr.id,
            outcome="denied",
            attrs={"from": current, "to": target},
        )
        raise
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="status_changed",
            actor=actor,
            from_status=current,
            to_status=target,
            reason=reason,
            data=data or {},
        ),
    )
    log.info(
        "cr.status_changed",
        cr_id=cr.id,
        outcome="ok",
        attrs={"from": current, "to": target},
    )
    return await crs.update_cr(
        session, cr.id, status=target, status_at=datetime.now(UTC)
    )


async def _approved(session: Session, cr: CrRow) -> None:
    for q in await questions.list_questions(session, cr.id):
        if q.status == "stated":
            found = await departments.list_departments(session, cr.org_id)
            name = next(
                (d.name for d in found if d.id == q.department_id), "Its department"
            )
            msg = f"{name} hasn't approved {label(q)}"
            raise TransitionError(msg)


def current_fingerprint(bundle: Bundle) -> str:
    decided = [
        (q.key, d.scope, d.value)
        for q in bundle.questions
        if q.decision_id
        and not q.key.startswith(CODE_KEY)  # code facts, not behaviour (ADR 0007 §5)
        and (d := bundle.decisions.get(q.decision_id))
        and d.status in IN_FORCE
    ]
    inputs = [(e.id, e.inputs) for e in bundle.examples]
    return fingerprint(decided, inputs)


async def score(session: Session, bundle: Bundle, fp: str) -> Assessment:
    """Assess the CR on its current evidence and keep the result (03 §2.3 phases)."""
    risk = assess(evidence(bundle))
    await risk_record.record(session, bundle.cr, fp, risk, previous=bundle.risk)
    return risk


async def reopen(session: Session, cr: CrRow, *, actor: str, reason: str) -> CrRow:
    """Wait for answers again: a disputed blocking answer, the guess check's question
    (ADR 0012 §5) or a contract superseded with a blocking question open. From
    exploring or business review that goes through ``needs_clarification`` (02 §2)."""
    if cr.status != "ready_to_explore":
        cr = await move(session, cr, "needs_clarification", actor=actor, reason=reason)
    return await move(session, cr, "awaiting_answers", actor=actor, reason=reason)


async def reroute(session: Session, cr: CrRow, *, actor: str) -> CrRow:
    """Ask what still waits in ``routed``: a department someone now signs off for, or a
    question the 5-per-person cap held back once its people have room. Each goes by its
    stored department and routing (``routing.again``), so a tag or a proposal stands. A
    ``needs_clarification`` CR with a question newly asked moves to
    ``awaiting_answers``."""
    bundle = await load(session, cr)
    waiting = [q for q in bundle.questions if q.status == "routed"]
    if not waiting:
        return cr
    people = holders(list(bundle.people.values()))
    open_now = Counter(
        p for q in bundle.questions if q.status in WAITING for p in q.routed_to
    )
    pending: list[routing.Pending] = []
    proposals: set[str] = set()
    for question in waiting:
        route = routing.again(
            question.key,
            dept(bundle, question.department_id),
            question.routed_to,
            people,
            cr.owner_id,
        )
        if tuple(question.routed_to) != route.routed_to:
            await questions.update_question(
                session,
                question.id,
                routed_to=list(route.routed_to),
                routing_reason=route.reason,
            )
        if route.proposal:
            proposals.add(question.id)
        if route.routed_to:
            pending.append(
                routing.Pending(
                    id=question.id,
                    routed_to=route.routed_to,
                    money_at_stake_cents=pricing.money(question.options),
                    blocking=question.blocking,
                    rank=pricing.rank(question.options, cr.fingerprint),
                )
            )
    asked = routing.this_round(pending, asked=open_now)
    now = datetime.now(UTC)
    for qid in asked:
        proposed = qid in proposals
        await questions.update_question(
            session, qid, status="proposed" if proposed else "asked", asked_at=now
        )
        event = "question.proposed" if proposed else "question.asked"
        log.info(event, cr_id=cr.id, outcome="ok")
    if asked and cr.status == "needs_clarification":
        cr = await move(session, cr, "awaiting_answers", actor=actor)
    return cr


def _brought_in(bundle: Bundle, live: ContractRow) -> str | None:
    """Who joined the version's signer set since it was built (a tag, or a newly
    involved department), in words; ``None`` when nobody did (ADR 0014 §4)."""
    risk = contract_risk(bundle, len(live.systems))
    inherits = coverage.stored(live.inherits)
    added = signoff.grew(live, signoff.signer_set(bundle, risk, inherits))
    names: list[str] = []
    for x in added:
        if (named := bundle.departments.get(x)) is not None:
            names.append(named.name)
        elif (person := bundle.people.get(x)) is not None:
            names.append(person.display_name)
    return " and ".join(names) if names else None


async def _supersede(
    session: Session, cr: CrRow, bundle: Bundle, *, actor: str
) -> CrRow:
    """A version in sign-off is superseded when the CR's fingerprint moved past it, or
    when its signer set grew (ADR 0014 §4), with a ``contract_superseded`` event (its
    signatures go with it: they're per version), and an ``awaiting_approvals`` CR goes
    back to business review (ADR 0012 §8.4). A signed version stands: past approval, a
    change is a new request."""
    live = bundle.contract
    if live is None or live.status != contract.SIGNING:
        return cr
    if live.fingerprint != cr.fingerprint:
        reason = f"The behaviour changed, so contract v{live.version} was superseded"
    elif joined := _brought_in(bundle, live):
        reason = f"{joined} was brought in, so contract v{live.version} was superseded"
    else:
        return cr
    return await _retire(session, cr, live, reason, actor=actor)


async def _retire(
    session: Session, cr: CrRow, live: ContractRow, reason: str, *, actor: str
) -> CrRow:
    """Supersede ``live`` with its event, then back to business review."""
    # Note: supersedes every live version of the CR, not (cr_id, version): there's
    # at most one live, and contracts.supersede (PACTIQ's) takes no version.
    await contracts.supersede(session, cr.id)
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="contract_superseded",
            actor=PACTIQ,
            reason=reason,
            data={"version": live.version},
        ),
    )
    log.info(
        "contract.superseded",
        cr_id=cr.id,
        outcome="ok",
        attrs={"version": live.version},
    )
    if cr.status == "awaiting_approvals":
        cr = await move(session, cr, "in_business_review", actor=actor, reason=reason)
    return cr


async def rerun_stale(session: Session, cr: CrRow, *, actor: str) -> CrRow:
    """ADR 0015 §3: Run again in sign-off on a stale snapshot (a contract closed since
    this CR simulated) supersedes the live version and goes back to business review,
    so PROTOLAB runs again with the new baselines. ``cr`` is locked by the caller. A
    no-op unless the CR waits on signatures and its snapshot is stale: a neighbour
    closing never supersedes a version by itself."""
    if cr.status != "awaiting_approvals" or cr.archived_at is not None:
        return cr
    bundle = await load(session, cr)
    live = bundle.contract
    held = signed_view.stale(bundle)
    if live is None or live.status != contract.SIGNING or not held:
        return cr
    names = " and ".join(dict.fromkeys(b.cr for b in held))
    verb = "was" if len({b.cr for b in held}) == 1 else "were"
    reason = (
        f"{names} {verb} approved since this simulated, so contract v{live.version}"
        " was superseded"
    )
    return await _retire(session, cr, live, reason, actor=actor)


async def close_signing(session: Session, cr: CrRow) -> CrRow:
    """Close sign-off once every signer role of the current version has signed (ADR
    0012 §8.3): ``approved_for_dev``, then ``contract.finalize`` (signed, the final
    risk, conformance frozen). ``cr`` is locked by the caller. A no-op outside
    ``awaiting_approvals``, with no version in sign-off at the CR's fingerprint, or
    while a signer department has no signature, a signer person hasn't signed (ADR 0014
    §4; one who left the project lapses), or a stated rule waits on its department
    (``ratify``; logged as ``contract.waiting``, a count only), so a second call
    changes nothing. A no-op too while the CR is archived: ``archive.unarchive`` calls
    it again. A version approved alone (no department involved, no one tagged,
    at any risk level) needs no signature: it closes at once unless a stated rule
    waits. ``approval.approve`` calls it after its move, and
    ``settle`` ends with it, so a department approving the last stated rule after
    every signature (or with none needed) closes sign-off too."""
    if cr.status != "awaiting_approvals" or cr.archived_at is not None:
        return cr
    bundle = await load(session, cr)
    row = bundle.contract
    if (
        row is None
        or row.status != contract.SIGNING
        or row.fingerprint != cr.fingerprint
    ):
        return cr
    departments, people = signoff.waiting(bundle, row)
    waiting = len(departments) + len(people) + len(ratify.unapproved(bundle))
    if waiting:
        log.info(
            "contract.waiting", cr_id=cr.id, outcome="ok", attrs={"waiting": waiting}
        )
        return cr
    # ADR 0015 §3, §6: closes in a project run one at a time, so this one reads every
    # version closed before it (its stale check, the parents it replaces). Taken only
    # now, after this CR's row (its caller's lock): rows first, then the project.
    await crs.lock_project_closes(session, cr.project_id)
    bundle = await load(session, cr)
    if stale := coverage.stale(bundle, bundle.simulation):  # Run again first
        log.info(
            "contract.waiting",
            cr_id=cr.id,
            outcome="ok",
            attrs={"waiting": 0, "stale": len(stale)},
        )
        return cr
    cr = await move(
        session,
        cr,
        "approved_for_dev",
        actor=PACTIQ,
        reason=f"Every signer signed contract v{row.version}"
        if not row.approved_alone
        else f"Approved by the requester alone at {row.approved_alone_level} risk: no"
        " department was involved",
    )
    await contract.finalize(session, cr, row)
    for parent in await lineage_close.after_signed(
        session, cr, row
    ):  # §6: wholly replaced
        await move(
            session,
            parent,
            "superseded",
            actor=PACTIQ,
            reason=f"Replaced by {cr.id}'s contract v{row.version}",
            data={"superseded_by": cr.id},
        )
    return cr


async def close_project_signing(session: Session, project_id: uuid.UUID) -> None:
    """Someone left the project: each of its CRs in sign-off re-checks its close, so a
    version waiting only on them (a tagged signer lapses, ADR 0014 §4) closes now, not
    at the next signature or ``settle``. Every such CR is locked first, in ID order,
    before any close takes the project's lock (``close_signing``): rows, then the
    project, as every other close path, so none waits on another in a cycle.

    Note: reads every CR of the project; filter by status in SQL if projects grow."""
    ids = sorted(
        cr.id
        for cr in await crs.list_crs(session, project_id)
        if cr.status == "awaiting_approvals"
    )
    locked = [cr for i in ids if (cr := await crs.get_cr(session, i, for_update=True))]
    for cr in locked:
        await close_signing(session, cr)


async def settle(session: Session, cr: CrRow, *, actor: str) -> CrRow:
    """After the decisions change: questions still waiting are routed again; a new
    fingerprint bumps the card version and re-scores risk, and supersedes a contract in
    sign-off (back to business review, then waiting for answers if a blocking question
    isn't settled); once every blocking question is settled, an ``awaiting_answers`` CR
    moves to ``ready_to_explore``, and the caller queues ``explore`` after the commit.
    Past clarification, the departments are asked to approve what the requester
    stated (``ratify.ask``); last, sign-off closes if nothing waits any more
    (``close_signing``)."""
    cr = await reroute(session, cr, actor=actor)
    bundle = await load(session, cr)
    fp = current_fingerprint(bundle)
    if fp != cr.fingerprint:
        cr = await crs.update_cr(
            session, cr.id, fingerprint=fp, card_version=cr.card_version + 1
        )
        log.info("cr.fingerprint_changed", cr_id=cr.id, outcome="ok")
        await score(session, bundle, fp)
    signing = cr.status == "awaiting_approvals"
    cr = await _supersede(session, cr, bundle, actor=actor)
    blocking_done = all(q.status in SETTLED for q in bundle.questions if q.blocking)
    if signing and cr.status == "in_business_review" and not blocking_done:
        cr = await reopen(
            session, cr, actor=actor, reason="A blocking decision is open again"
        )
    if cr.status == "awaiting_answers" and blocking_done:
        # The caller queues the explore stage after its commit (ADR 0007 §2).
        cr = await move(session, cr, "ready_to_explore", actor=actor)
    await ratify.ask(session, cr)
    return await close_signing(session, cr)
