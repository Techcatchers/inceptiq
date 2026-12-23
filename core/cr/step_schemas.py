"""The Timeline's agent steps, stages and totals:
one read for every viewer. Every figure is code's, from
the ``agent_run`` ledger and the CR's events; costs are estimates at list prices.

Who sees what: every viewer gets each step's time and outcome, the stages and the
totals' times. ``models``, every ``*_microusd`` and ``note`` are null for anyone but
an admin (``core.api.auth.deps.is_admin``, as the costs were), so app roles stay
access-only and no one else receives a figure of spend.
"""

import uuid
from typing import Literal

from pydantic import AwareDatetime

from core.cr.schema_base import PersonRef
from core.cr.schemas import DepartmentRef, Schema
from core.lifecycle.machine import Status


class CallOut(Schema):
    """One ``agent_run`` row: one model call (a PROTOLAB run's logic is one row for
    all its systems)."""

    id: uuid.UUID
    """The ``agent_run`` ID: ``GET …/timeline/calls/{id}`` opens it."""
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    timed: bool
    """False when ``ended_at`` is the job's end, not the call's (PROTOLAB before
    0.7.0)."""
    outcome: str | None
    """``ok``, ``schema_invalid``, ``error``; null while the call is open."""
    error_kind: str | None
    purpose: str | None
    """``frame``, ``cases``, ``logic``, ``evaluate``, ``read``, ``title``, ``link``,
    ``explore``; null on rows before 25 Nov."""
    run: int | None
    """PROTOLAB's run, 1 or 2 (1 to 3 at k = 3)."""
    tries: int
    """The Router's tries: above 1, the model service was retried."""
    refusals: int
    """Replies our checks refused and asked again inside the call."""


class ModelStep(Schema):
    alias: str
    """The ``config/models.yaml`` alias, never a provider's model ID."""
    calls: int
    seconds: float | None
    """Wall time the alias was busy: the union of its calls' windows (parallel calls
    count once). Null when any of its calls isn't timed, or one is open."""
    refused: int
    """Replies refused and asked again, over its calls."""
    failed: int
    """Calls that ended ``schema_invalid`` or ``error``."""
    tokens_in: int
    tokens_out: int
    cost_microusd: int
    """Millionths of a dollar: an integer, as money always is."""
    calls_detail: list[CallOut]
    """Oldest first."""


type StepLabel = Literal[
    "PROTOLAB simulated",
    "PROTOLAB re-derived",
    "LOGIQ read the request",
    "LOGIQ re-read the request",
    "LOGIQ named the request",
    "LOGIQ read the code",
]


class TimelineStep(Schema):
    id: str
    """The step's first ``agent_run`` ID, or its simulation's ID while no call is
    recorded: stable across reads, for the web's keys."""
    at: AwareDatetime
    """When it started: a simulation's own start, else its first call's."""
    agent: str
    """``LOGIQ`` or ``PROTOLAB``."""
    label: str
    """Plain words (``StepLabel``); ``<agent> ran`` for a run no step names yet."""
    ended_at: AwareDatetime | None
    """A simulation's own end, else its last call's; null while running."""
    seconds: float | None
    """``ended_at - at``; null while running."""
    timed: bool
    """False when any call's end wasn't recorded (PROTOLAB before 0.7.0): its
    models' ``seconds`` are null, and the step counts whole in the totals."""
    outcome: str | None
    """A simulation's own (``ok``, ``error``, ``schema_invalid``, ``no_logic``); else
    the worst call's (``ok``, ``schema_invalid``, ``error``); null while running."""
    error_kind: str | None
    """The simulation's own, else the first failed call's."""
    refused: int
    """Replies refused and asked again over the step's calls: "1 reply refused, the
    run went on"."""
    simulation_id: str | None
    total_microusd: int | None
    """Admins only."""
    models: list[ModelStep] | None
    """Admins only, in the order the aliases first ran; ``[]`` for a simulation with
    no call recorded yet (PROTOLAB records its calls when the run finishes)."""


type WaitKind = Literal["answers", "approval", "signatures", "retry"]


class StageWait(Schema):
    kind: WaitKind
    """``answers``: the questions open in the span; ``approval``: the requester's;
    ``signatures``: the contract's signers; ``retry``: someone who may run it again
    after a step that didn't finish (the requester or an admin)."""
    people: list[PersonRef]
    departments: list[DepartmentRef]


class StageSpan(Schema):
    status: Status
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    """Null for the current status."""
    seconds: float
    """So far, for the current status."""
    via: list[Status]
    """Statuses passed in under a second just before it, folded in, oldest first
    ("after Impact mapped and Risk assessed"); ``started_at`` is the first's."""
    work_seconds: float
    """The span's overlap with the steps' windows: agents at work."""
    wait_seconds: float
    """The rest of a span that waits on people (questions, approval, sign-off, a
    hold); in any other span, its ``stopped_seconds``."""
    stopped_seconds: float
    """The part of the wait after a step that didn't finish, before the next step
    began: "7 h 54 min stopped after PROTOLAB didn't finish, waiting on someone to try
    again". 0 when none failed."""
    stopped_after: str | None
    """The ``TimelineStep.id`` that didn't finish (the last, when several)."""
    waiting_on: StageWait | None
    """Null while archived: nobody is asked (``archived``)."""
    archived: bool
    """The current stage of an archived CR: the clock runs on, the wait names no
    one; the web says "archived" in its place."""
    event_id: int
    """The ``status_changed`` event that opened it."""


class Totals(Schema):
    elapsed_seconds: float
    """From the first status to now, or to ``closed_at``."""
    model_seconds: float
    """The union of every call's window; a step that isn't timed counts whole."""
    waiting_seconds: float
    """The stages' ``wait_seconds``."""
    other_seconds: float
    """The rest: the sandbox, the queue, syncs, code's own work."""
    microusd: int | None
    """Every call on the CR; admins only."""
    closed_at: AwareDatetime | None
    """When the clock stopped: approved for development (or on), or a terminal
    close; null while open. Set, the web says "Took …" rather than "Open for …"."""


class TimelineSteps(Schema):
    steps: list[TimelineStep]
    """Newest first, like the Timeline."""
    stages: list[StageSpan]
    """Newest first."""
    totals: Totals
    note: str | None
    """Shown beside a figure of spend ("Estimated at list prices"); admins only."""
