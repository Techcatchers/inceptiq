"""Change requests (ADR 0004 §7): Home's composer and Recent, and the CR page's tabs.

Every CR route goes through ``CurrentCr``, which loads the CR through its project's
gate. Reads are open to any signed-in user; the gate already makes every POST editor
or above. Views are per caller: For you and the badges depend on who asks.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from core.api.auth.deps import CurrentAuth, is_admin
from core.api.deps import (
    CurrentCr,
    CurrentPerson,
    CurrentProject,
    DbSession,
    Plugins,
    RequestTrace,
)
from core.api.problems import INVALID, NO_NUL, documented
from core.cr import (
    approval,
    areas,
    call_detail,
    expense,
    explore,
    impact_plan,
    impact_view,
    intake,
    lineage,
    loop,
    notice_read,
    ratify,
    replies,
    request_lists,
    request_page,
    simulate,
    stages,
    tabs,
    views,
)
from core.cr.answers import Refused
from core.cr.bundle import ARCHIVED, as_person, load
from core.cr.call_schemas import CallDetail
from core.cr.expense import ExpenseOut, SimulatedExpenseOut
from core.cr.for_you import ForYou
from core.cr.impact_schemas import ImpactOut
from core.cr.list_schemas import WAITING, CrList, ListSort
from core.cr.request_lists import Filters
from core.cr.run_state import CANCELLED
from core.cr.schemas import (
    Accepted,
    ApprovalIn,
    CrOut,
    ReplyIn,
)
from core.cr.step_schemas import TimelineSteps
from core.cr.tab_schemas import (
    BehaviourOut,
    Entry,
    EventOut,
    PersonOnCr,
    RiskOut,
    SimulatedBehaviourOut,
)
from core.db.repos import crs

NO_CR = documented(404)

router = APIRouter(prefix="/api", tags=["crs"], responses=INVALID)


@router.get("/projects/{project_id}/crs", operation_id="list_crs", responses=NO_CR)
async def list_crs(  # noqa: PLR0913, PLR0917 - the list's query, by name
    project: CurrentProject,
    person: CurrentPerson,
    session: DbSession,
    scope: request_lists.Scope = "all",
    q: Annotated[str | None, Query(max_length=200, pattern=NO_NUL)] = None,
    needs_you: bool = False,
    waiting: Annotated[str | None, Query(pattern=WAITING)] = None,
    raised_by: uuid.UUID | None = None,
    sort: ListSort = "updated",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CrList:
    """One flat page, ``sort``'s order over the whole list.
    ``all``: Home's Recent, every request not archived.
    ``mine``: open, the caller raised it. ``involved``: open, someone else raised it
    and it involves the caller. ``completed``: approved for dev or closed, and the
    caller's or involving them. ``archived``: archived, and the caller's or involving
    them; an archived request is on no other list. ``q``: every word hits the ID (its
    number, "CR-" optional), the title, the text, the ticket key (exactly) or who
    raised it. ``counts`` follow ``q`` alone; ``needs_you`` the tab as searched;
    ``facets`` the other filters too."""
    found = Filters(
        scope=scope,
        q=q,
        needs_you=needs_you,
        waiting=waiting.lower() if waiting else None,
        raised_by=raised_by,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return await request_page.list_page(session, project.id, person.id, found)


@router.get("/crs/{cr_id}", operation_id="get_cr", responses=NO_CR)
async def get_cr(cr: CurrentCr, person: CurrentPerson, session: DbSession) -> CrOut:
    """The header and tab badges. Poll every 2 s while ``run.state`` is ``running``."""
    return await lineage.page(session, cr, person)


@router.get("/crs/{cr_id}/for-you", operation_id="get_cr_for_you", responses=NO_CR)
async def get_cr_for_you(
    cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> ForYou:
    """What needs the caller on this CR; the first card is the focus (the caller's
    follow-up notices, when any, ADR 0015 §13)."""
    return await notice_read.for_you(session, cr, person.id)


@router.get(
    "/crs/{cr_id}/conversation", operation_id="get_cr_conversation", responses=NO_CR
)
async def get_cr_conversation(
    cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> list[Entry]:
    """Oldest first."""
    return tabs.conversation(await load(session, cr), person.id)


@router.get("/crs/{cr_id}/impact", operation_id="get_cr_impact", responses=NO_CR)
async def get_cr_impact(
    cr: CurrentCr, session: DbSession, registry: Plugins
) -> ImpactOut:
    """The latest exploration: where the change lands, LOGIQ's reading, and each file's
    owners, tests and churn, and each planning model's chosen line items. Poll every
    2 s while ``state`` is ``exploring``."""
    bundle = await load(session, cr)
    planning = await impact_plan.read(session, bundle, registry)
    return impact_view.impact(bundle, registry.line_url, planning)


@router.get("/crs/{cr_id}/people", operation_id="get_cr_people", responses=NO_CR)
async def get_cr_people(cr: CurrentCr, session: DbSession) -> list[PersonOnCr]:
    return tabs.people(await load(session, cr))


@router.get("/crs/{cr_id}/risk", operation_id="get_cr_risk", responses=NO_CR)
async def get_cr_risk(cr: CurrentCr, session: DbSession) -> RiskOut:
    """The latest assessment; 404 until LOGIQ's first run is scored."""
    risk = tabs.risk(await load(session, cr))
    if risk is None:
        raise HTTPException(status_code=404, detail="Not scored yet")
    return risk


@router.get("/crs/{cr_id}/timeline", operation_id="get_cr_timeline", responses=NO_CR)
async def get_cr_timeline(cr: CurrentCr, session: DbSession) -> list[EventOut]:
    """Newest first."""
    return tabs.timeline(await load(session, cr))


@router.get("/crs/{cr_id}/timeline/steps", operation_id="get_cr_steps", responses=NO_CR)
async def get_cr_steps(
    cr: CurrentCr, session: DbSession, caller: CurrentAuth
) -> TimelineSteps:
    """The Timeline's agent steps and stages, newest first, and its totals, for every
    viewer. Models, calls and every estimated cost are null for anyone but an admin, so
    no one else receives a figure of spend."""
    bundle = await load(session, cr)
    return await stages.timeline(
        session, bundle, admin=is_admin(caller), now=datetime.now(UTC)
    )


@router.get(
    "/crs/{cr_id}/timeline/calls/{call_id}",
    operation_id="get_cr_call",
    responses=documented(403, 404),
)
async def get_cr_call(
    call_id: uuid.UUID, cr: CurrentCr, session: DbSession, caller: CurrentAuth
) -> CallDetail:
    """One model call of a step, for admins (403 for anyone else, as spend is): its
    ledger row, what its prompt held by reference and what it returned as stored.
    Never a prompt or a reply's text, no source text beyond what Simulate shows, and
    never a connected database's row. 404 when the call isn't this CR's."""
    if not is_admin(caller):
        raise HTTPException(status_code=403, detail="Admins only")
    found = await call_detail.load(session, await load(session, cr), call_id)
    if found is None:
        raise HTTPException(status_code=404, detail="No such call on this request")
    return found


@router.post(
    "/crs/{cr_id}/messages",
    operation_id="post_cr_message",
    status_code=201,
    responses=documented(403, 404, 409),
)
async def post_cr_message(
    body: ReplyIn,
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> Entry:
    """A reply; also the Simulate tab's "Ask for a change". The requirement owner's
    reply while the CR waits on clarification reopens it and queues LOGIQ to read the
    request again (ADR 0008 §1); anyone else's, or one at another time, is stored and
    shown. A reply never answers a question: the card does. ``mentions`` (the owner's
    only: 403 for anyone else) ask a department's sign-off people the questions of it
    waiting on the owner, or assign a person those of their departments (ADR 0014 §5);
    422 for a department or person not the project's. A viewer replies only on their
    own CR (403). 409 while the CR is archived. The text is never scanned."""
    if person.id != cr.owner_id and person.app_role == "viewer":
        raise HTTPException(status_code=403, detail="A viewer replies on their own CR")
    if cr.archived_at is not None:
        raise HTTPException(status_code=409, detail=ARCHIVED)
    if body.mentions and person.id != cr.owner_id:
        raise HTTPException(
            status_code=403, detail="Only the requirement owner mentions someone"
        )
    try:
        posted = await replies.post(
            session, cr, person.id, body.text, mentions=body.mentions
        )
    except Refused as refused:
        await session.rollback()
        raise HTTPException(status_code=refused.status, detail=refused.detail) from None
    await session.commit()
    if posted.reopened:
        await intake.requeue(
            cr.id, request_id=trace.request_id, traceparent=trace.traceparent
        )
    fresh = await crs.get_cr(session, cr.id)
    assert fresh is not None  # noqa: S101 - nothing deletes a CR
    return tabs.entry(await load(session, fresh), posted.event, person.id)


@router.post(
    "/crs/{cr_id}/retry",
    operation_id="retry_cr",
    status_code=202,
    responses=documented(404, 409),
)
async def retry_cr(
    cr: CurrentCr, session: DbSession, trace: RequestTrace, registry: Plugins
) -> Accepted:
    """Queue the failed stage again, or explore again: also accepted when the last
    exploration failed, a repo was ``failed`` or ``blocked_on_access``, Impact is
    ``stale``, or a chosen planning model is ``stale`` or ``removed``. 409 otherwise,
    and while the CR is archived."""
    if cr.archived_at is not None:
        raise HTTPException(status_code=409, detail=ARCHIVED)
    bundle = await load(session, cr)
    if views.run_of(bundle).stage == "explore":
        planning = await impact_plan.read(session, bundle, registry)
        if not impact_view.can_explore_again(bundle, planning):
            raise HTTPException(status_code=409, detail="Nothing to explore again")
        await explore.enqueue(
            cr.id, request_id=trace.request_id, traceparent=trace.traceparent
        )
        return Accepted(id=cr.id, status=views.status_of(cr))
    run = bundle.run
    if run is None or run.outcome != "error":
        raise HTTPException(status_code=409, detail="LOGIQ's last run didn't fail")
    if run.error_kind == CANCELLED:
        raise HTTPException(
            status_code=409, detail="It was cancelled: run it again as written instead"
        )
    await intake.request_run(session, cr)
    await session.commit()
    await intake.enqueue(
        cr.id, request_id=trace.request_id, traceparent=trace.traceparent
    )
    return Accepted(id=cr.id, status=views.status_of(cr))


@router.post(
    "/crs/{cr_id}/reroute",
    operation_id="reroute_cr",
    responses=documented(403, 404, 409),
)
async def reroute_cr(cr: CurrentCr, person: CurrentPerson, session: DbSession) -> CrOut:
    """Route again the questions nobody was asked (a role nobody held, or past the
    5-per-person cap): the owner calls it once a role is assigned. 409 while the CR is
    archived."""
    if person.id != cr.owner_id:
        raise HTTPException(
            status_code=403, detail="Only the requirement owner reroutes"
        )
    if cr.archived_at is not None:
        raise HTTPException(status_code=409, detail=ARCHIVED)
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    locked = await loop.reroute(session, locked, actor=as_person(person.id))
    await ratify.ask(session, locked)  # a stated answer nobody could approve before
    await session.commit()
    fresh = await crs.get_cr(session, cr.id)
    assert fresh is not None  # noqa: S101 - nothing deletes a CR
    return await lineage.page(session, fresh, person)


@router.get("/crs/{cr_id}/behaviour", operation_id="get_cr_behaviour", responses=NO_CR)
async def get_cr_behaviour(cr: CurrentCr, session: DbSession) -> BehaviourOut:
    """Simulate's "Approve the behaviour": the decisions as engine rules, run on the
    hero example. 404 until every blocking decision is in."""
    found = simulate.behaviour(await load(session, cr))
    if found is None:
        raise HTTPException(status_code=404, detail="Not every blocking decision is in")
    return found


@router.get("/crs/{cr_id}/expense", operation_id="get_cr_expense", responses=NO_CR)
async def get_cr_expense(
    cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> ExpenseOut | SimulatedExpenseOut | None:
    """Finance's card: the behaviour against the Forecast reading on the project's
    normal examples. 404 until the behaviour can be shown, or with no Forecast
    reading; 422 when the engine refuses the Forecast reading. On a CR with no
    examples (ADR 0012 §8.7): the simulation's money output, or null for no card.
    ``kind`` tells the two apart. A caller who may not see it (``expense.visible_to``)
    gets the same "no card" answer."""
    bundle = await load(session, cr)
    shown = expense.visible_to(bundle, person.id)
    if simulate.hero(bundle.examples) is None:
        return expense.simulated(bundle, datetime.now(UTC)) if shown else None
    if not shown:
        raise HTTPException(status_code=404, detail="No expense to show yet")
    found = expense.expense(bundle, datetime.now(UTC))
    if found is None:
        raise HTTPException(status_code=404, detail="No expense to show yet")
    return found


@router.post(
    "/crs/{cr_id}/behaviour/approval",
    operation_id="approve_behaviour",
    responses=documented(403, 404, 409),
)
async def approve_behaviour(
    body: ApprovalIn, cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> BehaviourOut | SimulatedBehaviourOut:
    """The requirement owner approves the intent, pinned to the fingerprint they saw:
    403 for anyone else; 409 when the fingerprint has moved on, or while a decision is
    unpriced. On a CR with no examples it is the current simulation's behaviour
    (ADR 0012 §8.7, ``kind: simulation``), pinned to the ``simulation_id`` they saw
    too: 409 for another or none, 409 while PROTOLAB is still simulating, and 409 with
    the contract's problems (a guess PROTOLAB asked included); then PACTIQ builds the
    contract and the CR moves to ``awaiting_approvals`` (ADR 0012 §8.2). The risk
    floors' areas are resolved first, outside the transaction, so the contract's
    signers are built against the project's current departments (ADR 0014 §2). 409
    while the CR is archived."""
    if person.id != cr.owner_id:  # before any model call; approve checks it again
        raise HTTPException(
            status_code=403, detail="Only the requirement owner approves"
        )
    if cr.archived_at is not None:  # before any model call; approve checks it again
        raise HTTPException(status_code=409, detail=ARCHIVED)
    await session.commit()  # nothing held while the Matcher answers
    await areas.resolve(cr.org_id, cr.project_id, ())
    try:
        locked = await approval.approve(
            session, cr.id, person.id, body.fingerprint, body.simulation_id
        )
    except approval.StaleSnapshot:
        raise  # a problem with its own type (``problems._stale``)
    except approval.SimulationNotHeld:
        raise  # a problem with its own type (``problems._not_held``)
    except Refused as refused:
        raise HTTPException(status_code=refused.status, detail=refused.detail) from None
    await session.commit()
    found = simulate.approvable(await load(session, locked))
    assert found is not None  # noqa: S101 - nothing it depends on changed
    return found
