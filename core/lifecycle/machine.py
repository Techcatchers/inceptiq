"""The CR lifecycle (PRD 02 §2, ADR 0004 §3): the transition table as data, the status as
a fold over status events, and the CR's fingerprint. Pure: no I/O.

Side statuses are reachable from any open status, each with a reason. ``reopened`` goes
back to ``understanding``; ``on_hold`` resumes only through ``reopened`` (Note: 02 §2
doesn't say where a hold returns to, so it re-runs understanding).
"""

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Literal, get_args

from pydantic import JsonValue

type Status = Literal[
    "received",
    "understanding",
    "needs_clarification",
    "awaiting_answers",
    "ready_to_explore",
    "exploring",
    "impact_mapped",
    "risk_assessed",
    "in_business_review",
    "awaiting_approvals",
    "approved_for_dev",
    "in_development",
    "verifying",
    "verified",
    "released",
    "learned",
    "on_hold",
    "rejected",
    "withdrawn",
    "superseded",
    "reopened",
]
STATUSES: tuple[Status, ...] = get_args(Status.__value__)

MAIN: Mapping[Status, frozenset[Status]] = {
    "received": frozenset({"understanding"}),
    "understanding": frozenset({"needs_clarification", "ready_to_explore"}),
    "needs_clarification": frozenset({"awaiting_answers"}),
    "awaiting_answers": frozenset({"ready_to_explore", "needs_clarification"}),
    "ready_to_explore": frozenset({"exploring", "awaiting_answers"}),
    "exploring": frozenset({"impact_mapped", "needs_clarification"}),
    "impact_mapped": frozenset({"risk_assessed"}),
    "risk_assessed": frozenset({"in_business_review"}),
    "in_business_review": frozenset({"awaiting_approvals", "needs_clarification"}),
    "awaiting_approvals": frozenset({"approved_for_dev", "in_business_review"}),
    "approved_for_dev": frozenset({"in_development"}),
    "in_development": frozenset({"verifying"}),
    "verifying": frozenset({"verified", "in_development"}),
    "verified": frozenset({"released"}),
    "released": frozenset({"learned"}),
    "learned": frozenset(),
    "on_hold": frozenset({"reopened"}),
    "rejected": frozenset(),
    "withdrawn": frozenset(),
    "superseded": frozenset(),
    "reopened": frozenset({"understanding"}),
}
"""02 §2's table: each status and where it may go next. ``ready_to_explore →
awaiting_answers`` isn't in 02 §2: a blocking answer disputed after the CR was ready
reopens the wait (ADR 0004 §3)."""
SIDE: frozenset[Status] = frozenset(
    {"on_hold", "rejected", "withdrawn", "superseded", "reopened"}
)
TERMINAL: frozenset[Status] = frozenset(
    {"learned", "rejected", "withdrawn", "superseded"}
)


class TransitionError(Exception):
    """A transition the table refuses: the API answers 409."""


def allowed(current: Status | None, target: Status) -> bool:
    """Whether ``current → target`` is in the table. ``None`` is a new CR."""
    if current is None:
        return target == "received"
    if target in SIDE and current not in TERMINAL and target != current:
        return True
    return target in MAIN[current]


def check(current: Status | None, target: Status, reason: str | None = None) -> None:
    """Raise unless ``current → target`` is allowed; a side status needs a reason.

    Raises:
        TransitionError: the table refuses it.
    """
    if not allowed(current, target):
        msg = f"{current or 'new'} → {target} isn't allowed"
        raise TransitionError(msg)
    if target in SIDE and not (reason and reason.strip()):
        msg = f"{target} needs a reason"
        raise TransitionError(msg)


def fold(changes: Iterable[tuple[Status | None, Status, str | None]]) -> Status:
    """The status after replaying ``(from, to, reason)`` status events in order.

    Raises:
        TransitionError: an event doesn't start where the last ended, or the table
            refuses it, or there are none.
    """
    status: Status | None = None
    for start, target, reason in changes:
        if start != status:
            msg = f"an event starts at {start}, but the CR is {status}"
            raise TransitionError(msg)
        check(status, target, reason)
        status = target
    if status is None:
        msg = "no status events"
        raise TransitionError(msg)
    return status


def _canonical(value: JsonValue) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(
    decisions: Iterable[tuple[str, Mapping[str, JsonValue], str]],
    examples: Iterable[tuple[str, Mapping[str, JsonValue]]],
) -> str:
    """sha256 over the CR's current decisions (key, scope, value) and its project's
    examples (ID, inputs), each sorted, so order never changes it (ADR 0004 §3)."""
    body: dict[str, list[str]] = {
        "decisions": sorted(
            _canonical([key, dict(scope), value]) for key, scope, value in decisions
        ),
        "examples": sorted(_canonical([eid, dict(inputs)]) for eid, inputs in examples),
    }
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()
