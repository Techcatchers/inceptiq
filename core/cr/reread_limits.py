"""How many times LOGIQ re-reads a request on its owner's replies (ADR 0008 §1), and the
count against it. Pure, so the stage reads it without the loop that ``reread`` needs."""

from collections.abc import Sequence

from core.db.cr_rows import EventRow

MAX_REREADS = 10
"""Re-reads a CR may have: past it, a reply is stored with a finding."""
REASON = "The owner replied"
"""The reason on a re-read's move to ``reopened``: what ``rereads`` counts."""
CAPPED = f"LOGIQ has re-read this request {MAX_REREADS} times"


def since_edit(events: Sequence[EventRow]) -> list[EventRow]:
    """The events after the request's last edit: an edit is a fresh request, read anew
    (``reread.owner_replies`` drops the replies before it too)."""
    since = max((e.id for e in events if e.type == "edited"), default=0)
    return [e for e in events if e.id > since]


def rereads(events: Sequence[EventRow]) -> int:
    """Re-reads since the last edit."""
    return sum(
        1
        for e in since_edit(events)
        if e.to_status == "reopened" and e.reason == REASON
    )


def capped(events: Sequence[EventRow]) -> bool:
    """An owner reply is stored but no longer read."""
    return rereads(events) >= MAX_REREADS
