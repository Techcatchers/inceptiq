"""The evaluator's contract (ADR 0012 §12.5, §12.6): ``EvalInput``, typed and built by
code, never by a model; ``Evaluation``, its strict reply; and ``StoredEvaluation``, the
``simulation.evaluation`` column (migration 0018).

The evaluator writes no code and states no figure: a score is a level of the fixed
rubric below, 0 to 4, and a reason passes check 8. It sees runs labelled ``a`` and
``b``, never an alias or a vendor, no program text, no trace and no read row.
"""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from core.agents.clip import clipping
from core.agents.protolab.params import Param
from core.agents.protolab.schemas import (
    Change,
    Cite,
    Draft,
    Outputs,
    OutputSpec,
    Record,
    RecordSchema,
    ScenarioKind,
)
from core.agents.protolab.structure import Out, Scalar

type Section = Literal["logic", "params", "edge_cases", "explanation", "draft"]
type Check = Literal["cites", "ast", "trace", "execution", "figures", "draft", "claims"]
type Side = Literal["a", "b"]
type SectionPick = Literal["a", "b", "both", "tie"]
SECTIONS: tuple[Section, ...] = (
    "logic",
    "params",
    "edge_cases",
    "explanation",
    "draft",
)
"""In order; ``draft`` only for a system where either run has one."""
CHECKS: tuple[Check, ...] = (
    "cites", "ast", "trace", "execution", "figures", "draft", "claims",
)  # fmt: skip
MIN_SCORE, MAX_SCORE = 0, 4
GOOD = 3
"""Equal scores at least this good are ``both``; below it, ``tie`` (§12.6)."""
MAX_REASON = 160
MAX_SIDE_SCENARIOS = 5
"""Scenario IDs a side's reasons rest on (§12.6)."""
type Scope = Literal["full", "today"]
RUBRIC: dict[Section, tuple[str, str, str, str, str]] = {
    "logic": (
        "Does something else",
        "Misreads part of the request or the source",
        "Right on normal cases; wrong or unclear on one boundary or exception",
        "Right; one unrequested difference that changes no case's outcome",
        "Today does what the cited source does; after changes exactly what the"
        " request and decisions say",
    ),
    "params": (
        "Ignores the decisions",
        "Several unused or misused",
        "One decided param unused or misused",
        "All used; one in a place the request doesn't clearly put it",
        "Every decided and bound param used as given; an assumed param only where"
        " nothing was decided",
    ),
    "edge_cases": (
        "Most wrong",
        "Several wrong",
        "One boundary or exception wrong, or one error",
        "One result debatable but defensible",
        "Every boundary lands where the request puts it; every exception handled,"
        " with no error",
    ),
    "explanation": (
        "Contradicts the outputs",
        "Mostly unhelpful",
        "Partly inconsistent with the outputs",
        "Accurate but vague",
        "Plain business words; consistent with the outputs",
    ),
    "draft": (
        "Unrelated or harmful. No draft where change.needed scores 0",
        "Wrong place, or misses part",
        "Right place, partly wrong",
        "Right, but larger than needed",
        "The smallest change at the owning system that gives the to-be; no draft,"
        " rightly, where no change is needed",
    ),
}
"""§12.6's levels, index = score. The prompt carries this table verbatim."""

Score = Annotated[int, Field(ge=MIN_SCORE, le=MAX_SCORE)]
Reason = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_REASON), clipping(MAX_REASON)
]
"""Clipped at a word over the cap, never refused (``core.agents.clip``, 0.6.1)."""


def pick_for(a: float, b: float, sections: int = 1) -> SectionPick:
    """§12.6's rule: the higher side; equal and at least ``GOOD`` a section is
    ``both``, else ``tie``. ``sections`` scales the bar for summed scores."""
    if a != b:
        return "a" if a > b else "b"
    return "both" if a >= GOOD * sections else "tie"


# -- the input, built by code ---------------------------------------------------------


class EvalDecision(Out):
    label: str
    key: str
    question: str
    value: str


class EvalPiece(Out):
    ref: str
    text: str


class EvalSource(Out):
    system: str
    kind: Literal["code", "planning", "database"]
    label: str
    pieces: list[EvalPiece]


class EvalScenario(Out):
    """A union scenario; a read scenario shows its generated fallback, never a row."""

    id: str
    kind: ScenarioKind
    title: str
    by: Literal["a", "b", "kept"]
    record: Record
    exercises: list[str]
    sets: dict[str, Scalar] = Field(default_factory=dict[str, Scalar])


class EvalSystem(Out):
    system: str
    label: str
    sections: list[Section]


class EvalDiffer(Out):
    """A cell whose figures differ materially (``pick.differs``), and which outputs."""

    scenario: str
    system: str
    outputs: list[str]


class CheckIn(Out):
    """A code gate's result, code-written."""

    check: Check
    ok: bool
    detail: str


class ReadSet(Out):
    fields: list[str]
    params: list[str]
    proposed: list[str] = Field(default_factory=list[str])


class Reads(Out):
    as_is: ReadSet
    to_be: ReadSet | None
    """None in ``scope="today"`` (act 6): there is no after to read."""


class ScenarioOutputs(Out):
    scenario: str
    as_is: Outputs | None
    to_be: Outputs | None
    error: str | None = None


class RunSystemIn(Out):
    system: str
    checks: list[CheckIn]
    cites: list[Cite]
    reads: Reads
    change: Change
    today: str
    after: str
    """The run's plain-language lines, joined (check 8 passed)."""
    outputs: list[ScenarioOutputs]
    draft: Draft | None = None


class RunIn(Out):
    label: Side
    systems: list[RunSystemIn]


class EvalInput(Out):
    """What the evaluator reads, rendered as delimited data (§3's ``data()``)."""

    scope: Scope = "full"
    """Code's: ``today`` for act 6's logic-only pair (§12.9), where the to-be is the
    signed contract's, so no to-be output or read is sent and logic is scored on
    today alone."""
    request: str
    card: str
    decisions: list[EvalDecision]
    params: list[Param]
    """The skeleton's, bound ones included."""
    record_schema: RecordSchema
    outputs: list[OutputSpec]
    sources: list[EvalSource]
    scenarios: list[EvalScenario]
    systems: list[EvalSystem]
    differ: list[EvalDiffer]
    runs: Annotated[list[RunIn], Field(min_length=2, max_length=2)]


# -- the reply ------------------------------------------------------------------------


class SideScore(Out):
    score: Score
    reasons: Annotated[list[Reason], Field(min_length=1, max_length=3)]
    scenarios: Annotated[list[str], Field(max_length=MAX_SIDE_SCENARIOS)] = Field(
        default_factory=list[str]
    )


class SectionScore(Out):
    section: Section
    a: SideScore
    b: SideScore
    pick: SectionPick


class SystemScore(Out):
    system: str
    sections: list[SectionScore]


class Coverage(Out):
    scenario: str
    verdict: Literal["keep", "duplicate"]
    of: str | None = None
    reasons: Annotated[list[Reason], Field(max_length=2)] = Field(
        default_factory=list[Reason]
    )


class Overall(Out):
    pick: SectionPick
    reasons: Annotated[list[Reason], Field(min_length=1, max_length=3)]


class Evaluation(Out):
    systems: list[SystemScore]
    coverage: list[Coverage]
    overall: Overall


# -- the stored column ----------------------------------------------------------------


class StoredEvaluation(Out):
    """``simulation.evaluation``. ``orders[0]`` shows Run 1 as ``a``, ``orders[1]``
    Run 2 as ``a``; a slot is null when that order didn't validate after its retry.
    Means, flips and section picks are code's, from these (``scoring``)."""

    alias: str
    version: str
    orders: Annotated[list[Evaluation | None], Field(min_length=2, max_length=2)]
    failed: Literal["schema_invalid", "provider_error"] | None = None
    """Set when neither order came back: code makes its own choice (§12.7)."""
