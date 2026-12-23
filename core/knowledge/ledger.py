"""The decision ledger (PRD 05 §2, ADR 0004 §5): what was decided, by whom, against
what, and the history a key carries. Over the repositories; nothing else writes
decisions."""

import uuid
from typing import Literal

from pydantic import JsonValue

from core.db import Session
from core.db.cr_rows import DecisionEventRow, DecisionRow, NewDecision, QuestionRow
from core.db.repos import decisions, questions
from core.logging import get_logger

log = get_logger("core.knowledge")


async def on_key(session: Session, org_id: uuid.UUID, key: str) -> list[DecisionRow]:
    """Every decision on ``key``, newest first: the don't-ask-twice lookup's input."""
    return await decisions.by_key(session, org_id, key)


async def record(  # noqa: PLR0913 - the decision's parts, by name
    session: Session,
    *,
    org_id: uuid.UUID,
    question: QuestionRow,
    value: str,
    rules: dict[str, JsonValue] | None,
    by: uuid.UUID,
    status: Literal["confirmed", "stated"] = "confirmed",
) -> DecisionRow:
    """Decide ``question``: a new decision, which supersedes the one it had, and the
    question marked ``status``. ``stated``: the requester answered for a department,
    in force for this CR only until the department approves (ADR 0010 §3)."""
    decided = await decisions.add_decision(
        session,
        org_id,
        NewDecision(
            key=question.key,
            scope=question.scope,
            value=value,
            department_id=question.department_id,
            decided_by=by,
            rules=rules,
            cr_id=question.cr_id,
            given_against=question.given_against,
            status=status,
        ),
    )
    if question.decision_id is not None:
        await decisions.supersede(session, question.decision_id, decided.id)
        log.info(
            "decision.superseded",
            cr_id=question.cr_id,
            decision_id=question.decision_id,
        )
    await questions.update_question(
        session, question.id, decision_id=decided.id, status=status
    )
    event = "decision.stated" if status == "stated" else "decision.confirmed"
    log.info(event, cr_id=question.cr_id, decision_id=decided.id)
    return decided


async def dispute(session: Session, question: QuestionRow) -> None:
    """Two authorities differ: the question is ``disputed``, and its decision too, so
    it is neither reused, nor fingerprinted, nor in the behaviour until resolved."""
    await questions.update_question(session, question.id, status="disputed")
    if question.decision_id is not None:
        await decisions.set_status(session, question.decision_id, "disputed")
    log.info("question.disputed", cr_id=question.cr_id, outcome="ok")


async def retire(
    session: Session,
    *,
    org_id: uuid.UUID,
    decision_id: str,
    actor: uuid.UUID,
    reason: str,
    superseded_by: str | None = None,
) -> DecisionEventRow:
    """An admin retires a decision, or supersedes it with ``superseded_by`` (ADR 0017
    §5): it is never reused by a new question, and stays in force on the CRs that
    hold it. The caller locked the row and checked the request; the caller logs
    ``decision.retired`` with the holders it counted."""
    return await decisions.retire(
        session,
        org_id=org_id,
        decision_id=decision_id,
        actor=actor,
        reason=reason,
        superseded_by=superseded_by,
    )
