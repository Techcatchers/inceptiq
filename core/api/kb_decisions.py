"""The Knowledge base's org routes (ADR 0017 §2, §5): the org's decisions, one with its
history and holders, and an admin's retire or supersede. Admins only, reads included.
Decisions are org-wide; ``project_id`` keeps those decided or reused on a project's
requests, through the project gate."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from core.api.auth.deps import require_admin
from core.api.deps import CurrentOrg, CurrentPerson, DbSession
from core.api.problems import INVALID, NO_NUL
from core.cr import kb_decisions
from core.cr.answers import Refused
from core.cr.kb_decisions import (
    KbDecision,
    KbDecisionPage,
    KbDecisionStatus,
    RetireIn,
)
from core.integrations.service import require_project
from core.knowledge import browse
from core.logging import get_logger

router = APIRouter(
    prefix="/api/kb",
    tags=["knowledge"],
    dependencies=[Depends(require_admin)],
    responses=INVALID | {403: {"description": "Forbidden: admin only"}},
)
NO_SUCH = "This decision doesn't exist"
log = get_logger("core.api.kb")


@router.get("/decisions", operation_id="kb_decisions")
async def decisions(  # noqa: PLR0913, PLR0917 - the page's filters, by name
    org: CurrentOrg,
    session: DbSession,
    q: Annotated[
        str | None, Query(min_length=browse.MIN_QUERY, max_length=200, pattern=NO_NUL)
    ] = None,
    status: Annotated[list[KbDecisionStatus] | None, Query()] = None,
    project_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> KbDecisionPage:
    """The org's decisions, newest first. ``status`` may repeat (In force is
    ``confirmed`` and ``disputed``); ``q`` matches the key or the value; with
    ``project_id``, those decided or reused on that project's requests (404 for a
    project the gate refuses)."""
    if project_id is not None:
        await require_project(session, org.id, project_id)
    try:
        return await kb_decisions.page(
            session,
            org.id,
            q=q,
            statuses=list(status or ()),
            project_id=project_id,
            cursor=cursor,
            limit=limit,
        )
    except browse.BadCursorError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/decisions/{decision_id}", operation_id="kb_decision")
async def decision(decision_id: str, org: CurrentOrg, session: DbSession) -> KbDecision:
    """One decision: what it relied on, the CR and question that decided it, the CRs
    that reuse it, the open ones that hold it, every decision on its key, and its
    history."""
    found = await kb_decisions.detail(session, org.id, decision_id)
    if found is None:
        raise HTTPException(status_code=404, detail=NO_SUCH)
    return found


@router.post(
    "/decisions/{decision_id}/retire",
    operation_id="kb_decision_retire",
    responses={
        409: {"description": "Superseded by an answer, stated, or disputed"},
    },
)
async def retire(
    decision_id: str,
    body: RetireIn,
    org: CurrentOrg,
    person: CurrentPerson,
    session: DbSession,
) -> KbDecision:
    """Retire a confirmed decision, or supersede it with a later confirmed decision on
    its key (``superseded_by``): never reused by a new question, in force still on the
    CRs that hold it. Idempotent: an already retired one answers unchanged. 409 for a
    decision superseded by an answer, stated or disputed."""
    try:
        found, changed = await kb_decisions.retire(
            session, org.id, decision_id, actor=person.id, body=body
        )
    except Refused as refused:
        await session.rollback()
        detail = NO_SUCH if refused.status == 404 else refused.detail
        raise HTTPException(status_code=refused.status, detail=detail) from None
    await session.commit()
    if changed:
        log.info(
            "decision.retired",
            decision_id=decision_id,
            outcome="ok",
            attrs={
                "superseded": body.superseded_by is not None,
                "holders_open": len(found.holders_open),
            },
        )
    return found
