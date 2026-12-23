"""The status sets a CR's questions and the CR itself are read through (ADR 0004 §5,
ADR 0010, ADR 0014). Pure constants, so any module reads them without
loading a ``Bundle``."""

from core.lifecycle.machine import TERMINAL

SETTLED = frozenset({"confirmed", "reused", "stated"})
"""Answered for this CR: a ``stated`` answer counts until its department differs."""
SUPERSEDED = "superseded"
"""Closed unanswered by an edit (``cancel.edit``): ``questions.list_questions`` leaves
it out unless asked, so it's out of every view, count, round and LOGIQ's "already
asked"."""
IN_FORCE = frozenset({"confirmed", "stated", "retired"})
"""What the fingerprint and behaviour read; only ``confirmed`` is reused (ADR 0010). A
``retired`` decision stays in force on the CRs that hold it, and is never reused by a
new question (ADR 0017 §5)."""
DONE: frozenset[str] = TERMINAL | {
    "approved_for_dev",
    "in_development",
    "verifying",
    "verified",
    "released",
}
"""Approved for dev, or closed: no stated answer is taken, no mention card shows."""
WAITING = frozenset({"asked", "disputed", "proposed"})
"""Waiting on someone's answer, under the per-person cap."""
ASKABLE = frozenset({"proposed", "routed", "asked"})
"""Where the requester may Ask (ADR 0010 §2): it waits on them or an unanswered
department. An edit supersedes these, and only these (``cancel.edit``)."""
