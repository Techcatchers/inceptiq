"""A department's approval of a rule the requester stated (ADR 0010 §3). The stated
answer is in force for its CR at once; its department is asked to approve it once the
request is clear (past clarification), and the contract can't be final until it has.
The approval is an ordinary answer: the same one confirms, another supersedes.

Note: approvals skip the per-person cap; each is one press.
"""

from datetime import UTC, datetime

from core.cr.bundle import Bundle, department_ref, label, load, person_ref
from core.cr.members import holders
from core.cr.schemas import Unapproved
from core.db import Session
from core.db.cr_rows import CrRow
from core.db.repos import questions
from core.logging import get_logger
from core.risk.routing import signers

CLARIFYING = frozenset(
    {
        "received",
        "understanding",
        "needs_clarification",
        "awaiting_answers",
        "reopened",
        "on_hold",
        "rejected",
        "withdrawn",
        "superseded",
        "learned",
    }
)
"""The request isn't clear yet, or it's closed: no department is asked to approve."""
log = get_logger("core.cr")


async def ask(session: Session, cr: CrRow) -> list[str]:
    """Route each ``stated`` question still with the requester (or with nobody, while
    nobody signed off for its department) to its department's sign-off people in the
    project, any of whom approves; returns the IDs sent. Nobody signing off leaves it
    with nobody, and the owner's card lists it (ADR 0014 §3)."""
    if cr.status in CLARIFYING:
        return []
    bundle = await load(session, cr)
    now = datetime.now(UTC)
    sent: list[str] = []
    people = holders(list(bundle.people.values()))
    for q in bundle.questions:
        if q.status != "stated" or q.routed_to not in ([cr.owner_id], []):
            continue
        department = department_ref(bundle, q.department_id)
        if department is None:
            continue  # the requester's own: nobody else approves it
        to = list(signers(department.id, people, cr.owner_id))
        if to == q.routed_to:
            continue  # still nobody
        await questions.update_question(
            session,
            q.id,
            routed_to=to,
            asked_at=now if to else None,
            routing_reason=f"{department.name} approves the requester's answer",
        )
        if to:
            sent.append(q.id)
            log.info("question.asked", cr_id=cr.id, outcome="ok")
    return sent


def unapproved(bundle: Bundle) -> list[Unapproved]:
    """What the contract still waits on: every ``stated`` question."""
    return [
        Unapproved(
            question_id=q.id,
            label=label(q),
            department=department_ref(bundle, q.department_id),
            asked=[
                person_ref(p)
                for i in q.routed_to
                if i != bundle.cr.owner_id and (p := bundle.people.get(i))
            ],
            asked_at=q.asked_at if q.routed_to != [bundle.cr.owner_id] else None,
        )
        for q in bundle.questions
        if q.status == "stated"
    ]
