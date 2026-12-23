"""LOGIQ re-reads the request when its owner replies (ADR 0008 §1). The request is the
owner's words, so only the requirement owner's replies join LOGIQ's input, and only
while the CR waits on clarification. A reply never answers a question: the card does.

The move uses 02 §2's table as it is: ``→ reopened`` (a side status) here, then
``reopened → understanding`` when the ``understand`` job starts. A burst of replies
makes one run: the job waits ``REPLY_WAIT_S`` before it reads, and loops, at most
``MAX_PASSES`` times, while replies keep arriving.

Note: after exploration starts, a changed request needs an explicit Reopen
(approvals reset); a reply there is stored and shown, not read.
"""

from collections.abc import Sequence

from core import llm
from core.agents.logiq import agent as logiq
from core.agents.logiq.agent import Asked, Reply
from core.cr.authors import is_author_question
from core.cr.bundle import LOGIQ, Bundle, as_person
from core.cr.loop import move
from core.cr.reread_limits import CAPPED, REASON, capped, since_edit
from core.cr.run_state import TRIGGERS
from core.db import Session
from core.db.cr_rows import CrRow, EventRow, NewEvent
from core.db.repos import crs

REPLY_WAIT_S = 5
"""The job's wait before it reads, so a burst of replies is read once."""
MAX_PASSES = 3
"""Re-reads in one job; past it, the worker's recover picks the open run up."""
JOB_TIMEOUT_S = llm.worst_case_s(logiq.CLARIFIER.model) + 240
"""The ``understand`` job's timeout: every try of a call that stalls, and room for a few
passes that don't."""
PASS_S = 250
"""Time a pass is given: with less left, the job stops and leaves the run open for
``recover``. Note: a typical pass, not the worst case (two tries of the alias's
``worst_case_s``)."""
READ = "read"
"""``agent_run.purpose`` of LOGIQ's read of the request."""


def triggers(cr: CrRow, author: str) -> bool:
    """A reply re-reads the request: its author (an event actor) is the requirement
    owner, and the CR is waiting on clarification and not archived. Anything else is
    only stored."""
    return (
        author == as_person(cr.owner_id)
        and cr.status in TRIGGERS
        and cr.archived_at is None
    )


def owner_replies(cr: CrRow, events: Sequence[EventRow]) -> list[tuple[int, Reply]]:
    """The owner's ``message`` events since the request's last edit, oldest first, with
    their event IDs: an edit restates the request, so earlier replies aren't read."""
    owner = as_person(cr.owner_id)
    since = max((e.id for e in events if e.type == "edited"), default=0)
    found = [
        (e.id, Reply(text=str(e.data.get("text", "")), at=e.at))
        for e in events
        if e.type == "message"
        and "text" in e.data
        and e.actor == owner
        and e.id > since
    ]
    return sorted(found, key=lambda pair: pair[0])


def asked(bundle: Bundle) -> list[Asked]:
    """The questions the CR already has, about its behaviour, with the answer decided:
    LOGIQ doesn't raise their keys again."""
    out: list[Asked] = []
    for q in sorted(bundle.questions, key=lambda q: q.seq):
        if is_author_question(q.key):
            continue  # about who wrote the code, not the request
        decided = bundle.decisions.get(q.decision_id or "")
        out.append(
            Asked(
                key=q.key,
                question=q.text,
                status=q.status,
                answer=decided.value if decided else None,
            )
        )
    return out


def read_through(events: Sequence[EventRow]) -> int:
    """The newest owner reply LOGIQ's latest reading read (0 for none), so the Explorer
    reads exactly the replies the card was made from."""
    found = next(
        (
            e.data.get("read_through")
            for e in reversed(events)
            if e.type == "finding" and "read_through" in e.data
        ),
        None,
    )
    return found if isinstance(found, int) else 0


def newer(cr: CrRow, events: Sequence[EventRow], read_through: int | None) -> bool:
    """An owner reply came in after the last one LOGIQ read."""
    return any(i > (read_through or 0) for i, _ in owner_replies(cr, events))


async def request_run(session: Session, cr: CrRow) -> None:
    """Open LOGIQ's run: the CR reads as running until the job closes it."""
    await crs.open_run(
        session,
        org_id=cr.org_id,
        cr_id=cr.id,
        agent="LOGIQ",
        version=logiq.VERSION,
        model=logiq.CLARIFIER.model,
        purpose=READ,  # kept when a Stop closes it
    )


async def request(session: Session, cr: CrRow) -> CrRow | None:
    """Reopen the CR for a re-read and open LOGIQ's run, in the caller's transaction
    (the CR row locked); the caller queues ``understand`` after the commit. None past
    ``reread_limits.MAX_REREADS`` since the last edit: the reply stays stored, with a
    finding once per edit."""
    events = await crs.list_events(session, cr.id)
    if capped(events):
        latest = since_edit(events)
        if not any(e.type == "finding" and e.reason == CAPPED for e in latest):
            await crs.add_event(
                session,
                cr.org_id,
                cr.id,
                NewEvent(
                    type="finding", actor=LOGIQ, reason=CAPPED, data={"text": CAPPED}
                ),
            )
        return None
    moved = await move(
        session, cr, "reopened", actor=as_person(cr.owner_id), reason=REASON
    )
    await request_run(session, moved)
    return moved
