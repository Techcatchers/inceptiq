"""The Impact tab's planning side (ADR 0016 §7 P4, as amended 25 Nov): each planning
model the exploration chose, its line items read back by ref in the stored order, what
they read and what reads them, and how much of a change. Every figure is counted by
code from the graph. Never a list item or a cell: a line item shows its module, name,
format and the start of its formula (else its notes' first line), exactly as the model
map sends them to LOGIQ's Linker."""

import uuid
from typing import Literal

from pydantic import NonNegativeInt, PositiveInt

from core.cr.schemas import Schema

type PlanState = Literal["done", "stale", "removed"]
type AreaState = Literal["likely", "unclear", "unlikely", "not_read"]
type Unmeasured = Literal[
    "churn_365d", "defect_history", "test_gap", "coordination", "owners"
]
UNMEASURED: tuple[Unmeasured, ...] = (
    "churn_365d",
    "defect_history",
    "test_gap",
    "coordination",
    "owners",
)
"""Code's risk factors a planning model has no measure for yet: shown as not
measured, never as failed and never as zero."""


class PlanNoteOut(Schema):
    """LOGIQ's Explorer on one line item's formula (the premise check reads them)."""

    changes: Literal["likely", "unlikely", "unclear"]
    why: str


class PlanItemOut(Schema):
    """A line item exploration chose, in the stored rank order."""

    ref: str
    module: str
    name: str
    format: str
    formula: str | None
    """The formula's start as the model map sends it: one line, its list items
    masked, at most ``model_map.FORMULA_CHARS``; null with no formula."""
    notes: str | None
    """The notes' first line, only when there is no formula (as the map); else null."""
    rank: PositiveInt
    """Its place among this model's chosen line items, 1 first."""
    areas: list[int]
    """The ``AreaOut.n`` of each Linker area whose entries resolved to it; empty when
    the request's words or meaning chose it alone."""
    in_impact_set: bool
    """False when LOGIQ's Explorer read it as ``unlikely`` to change."""
    note: PlanNoteOut | None
    """Null when the Explorer didn't read it (a line item with no formula is never
    sent), or hasn't yet."""
    reads: NonNegativeInt
    """The line items its formula reads."""
    read_by: NonNegativeInt
    """The line items whose formula reads it."""
    downstream: NonNegativeInt
    """Its transitive readers (``plan.DOWNSTREAM_DEPTH`` hops at most)."""
    downstream_modules: NonNegativeInt
    """The modules those sit in."""


class PlanWhyOut(Schema):
    kind: Literal["reads", "read_by"]
    """``reads``: it reads ``via``; ``read_by``: ``via`` reads it."""
    via: str
    """The line item it was reached from: a chosen one on the first hop, the first
    hop's line item on the second."""


class PlanTouchOut(Schema):
    """A line item two ``reads`` hops at most from a chosen one, either way: listed
    beside the ranking, never in it."""

    ref: str
    module: str
    name: str
    why: list[PlanWhyOut]


class PlanAreaOut(Schema):
    """One Linker area as this model maps it."""

    n: int
    """The ``AreaOut.n``."""
    state: AreaState
    """Rolled up by code over this model's line items of the area alone, as
    ``AreaOut.state`` is over code's functions: ``likely`` if any note is, else
    ``unclear``, else ``unlikely``; ``not_read`` when none was read."""


class PlanSizeOut(Schema):
    """How much of a change in this model, counted by code over its impact set: the
    chosen line items LOGIQ didn't read as ``unlikely``."""

    line_items: NonNegativeInt
    line_items_unread: NonNegativeInt
    """Of ``line_items``, those the Explorer didn't read: never counted as likely."""
    modules: NonNegativeInt
    readers: NonNegativeInt
    """Line items outside the set whose formula reads one in it."""
    reader_modules: list[str]
    """The modules those readers sit in, by name."""
    downstream: NonNegativeInt
    """The set's transitive readers outside it (``plan.DOWNSTREAM_DEPTH`` hops)."""


class PlanSystemOut(Schema):
    """One planning model exploration chose, in the stored order."""

    connection_id: uuid.UUID | None
    """Null once ``removed``."""
    system: str | None
    """The plugin's ID; null as ``connection_id``."""
    object: str
    label: str
    """The model's name as the map named it."""
    version: str | None
    """The version the snapshot read; null on a row that didn't pin it."""
    latest_version: str | None
    """The version the graph holds now; null once ``removed``."""
    state: PlanState
    """``done``: read at the version the graph holds (or no version was pinned, so
    there is nothing to compare: never offered as stale on a guess); ``stale``:
    synced since, so the line items are read at ``latest_version``; ``removed``: the
    graph holds none of its chosen line items now, the model itself or not. Stale
    and removed both offer Explore again."""
    rereading: bool
    """True while Explore again runs and this is the last run's reading, until the
    new run stores its own choice."""
    areas: list[PlanAreaOut]
    """The Linker areas named in this model, by ``n``."""
    items: list[PlanItemOut]
    touches: list[PlanTouchOut]
    size: PlanSizeOut | None
    """Null until LOGIQ's notes on the snapshot exist, as ``ImpactOut.size``."""
    unmeasured: list[Unmeasured]
    """Code's risk factors with no planning measure: not measured, not failed."""


class LinkModelOut(Schema):
    """What LOGIQ's Linker searched one planning model with (ADR 0016 §7 P3)."""

    object: str
    label: str
    tier: Literal["full", "names", "modules"]
    """How much of the model's map fit: line items with formulas, names, or modules
    with line-item counts."""
    terms: list[str]
    """The Linker's words this model's vocabulary holds."""
    terms_dropped: NonNegativeInt
