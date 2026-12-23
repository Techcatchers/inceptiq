"""Simulate's and the Contract page's two-run read models (ADR 0012 §12.9, §12.12): the
picks, the evaluation, the matrix counts and each run's code gates. Every field is
code's, from ``simulation.picks``, ``evaluation`` and ``runs``; a model writes none of
them. **Every run reference the API sends is 1-based** (``runs`` index + 1): ``n``,
``picks[].run``, ``provisional_run``, ``answer_run``, ``cells[].picked`` and
``dissent[].run``; the stored columns are 0-based. Null or empty on rows written
before migration 0018, and until the two-run pipeline fills them.
"""

from typing import Literal

from pydantic import Field

from core.agents.protolab.eval_schemas import Check, Section
from core.agents.protolab.pick import By, Verdict
from core.agents.protolab.schemas import Cite, Line
from core.agents.protolab.scoring import RunPick, State
from core.cr.schemas import PersonRef, Schema

type RunScores = dict[Literal["1", "2"], float]
"""A figure per run, by its number."""


class RunCheckOut(Schema):
    """One code gate on one run's system: code-written, never a model's text."""

    check: Check
    ok: bool
    detail: str
    """Code's fixed line for a failed gate; empty when it passed."""


class ParamReadOut(Schema):
    """One of the frame's params, and whether this run's programs read it."""

    name: str
    used: bool
    """Today's or the changed program names it by a string constant
    (``params['rate']``), as ``eval_input.read_names`` reads it: code's, never a
    model's say."""


class SimRunSystemOut(Schema):
    system: str
    ok: bool
    """The run's logic for this system came back and passed every gate."""
    checks: list[RunCheckOut]
    """Empty when the logic never came back (the run's ``failures`` say why)."""
    today: list[Line]
    """This run's own lines for the system, today (check 8 passed); empty when its
    logic didn't come back, or on rows stored before runs wrote them."""
    after: list[Line]
    """This run's own lines after the change, as ``today``."""
    cites: list[Cite]
    """What this run's programs cite, today's then the changed one's, each
    ``(ref, lines)`` once; empty when its logic didn't come back."""
    params_read: list[ParamReadOut]
    """The frame's params in its order, each with whether this run's programs read
    it; empty when its logic didn't come back or there is no frame."""


class PickReasonOut(Schema):
    text: str
    """The evaluator's reason, figure-free (check 8)."""
    scenarios: list[str]
    """The scenarios it points at, by ID."""


class PickQuestionOut(Schema):
    """The close call's question (§12.8)."""

    id: str
    label: str
    """``D3``."""
    text: str
    """The question row's ``text``."""
    state: Literal["open", "answered"]
    answer_run: int | None
    """The run the answer picked, 1 or 2; null while open or answered "Neither"."""


class PickOut(Schema):
    """One system's pick (§12.7)."""

    system: str
    run: int | None
    """1 or 2; null while a close call is open."""
    verdict: Verdict
    by: By
    """Who chose: the evaluator, code's choice, a person's answer, or the only run."""
    substance: RunScores | None
    """Logic, params and edge cases, each the mean of the two orders (0 to 12)."""
    substance_max: float
    """The substance scale's top (12), for "scored 11.5 to 7, of 12"."""
    total: RunScores | None
    higher_on: list[Section]
    """The sections where the picked (or provisional) run scored higher."""
    reasons: list[PickReasonOut] = Field(max_length=3)
    """The picked side's, de-duplicated across the orders, order 1's first."""
    question: PickQuestionOut | None
    provisional_run: int | None
    """On a close call nobody answered, the run the flow and the code follow (the
    higher substance, Run 1 on a tie); null otherwise."""
    left_out: bool
    """Still a close call after the CR's one round: its differing cases are left out of
    the contract, and nobody is asked again."""
    answered_by: PersonRef | None
    """Who answered the close call's question, while that answer is in force: its
    decision's ``decided_by``, else the latest answer's person (``pick_view.answered``).
    Null while open, with no question, or when that person isn't in the project."""


class SideOut(Schema):
    mean: float
    scores: list[int]
    """One per order that came back, order 1's first."""
    reasons: list[str]
    scenarios: list[str]


class EvalSectionOut(Schema):
    section: Section
    pick: RunPick
    order_flip: bool
    """The pick changed with the order: counted as ``tie``."""
    runs: dict[Literal["1", "2"], SideOut]


class EvalSystemOut(Schema):
    system: str
    sections: list[EvalSectionOut]


class CoverageOut(Schema):
    scenario: str
    verdict: Literal["keep", "duplicate"]
    of: str | None
    reasons: list[str]
    in_combined: bool
    """False only for a duplicate both runs give the same outputs as its ``of``."""


class OverallOut(Schema):
    pick: RunPick
    total: RunScores
    max: float
    reasons: list[str]


class EvaluationOut(Schema):
    state: State
    """``ok`` (both orders), ``one_order`` (the swap didn't come back) or ``failed``."""
    failed: Literal["schema_invalid", "provider_error"] | None
    overall: OverallOut | None
    systems: list[EvalSystemOut]
    coverage: list[CoverageOut]


class MatrixCountsOut(Schema):
    """The run summary's counts, from code: cells are scenario by system."""

    cells: int = Field(ge=0)
    agree: int = Field(ge=0)
    differ: int = Field(ge=0)
    close_call: int = Field(ge=0)
    single: int = Field(ge=0)
    close_call_systems: int = Field(ge=0)
    single_systems: list[str]


class ContractPickOut(Schema):
    """A pick as the contract's pinned simulation holds it, never copied."""

    system: str
    run: int | None
    verdict: Verdict
    by: By
    substance: RunScores | None
    substance_max: float
    """The substance scale's top (12)."""
    total: RunScores | None
    reasons: list[PickReasonOut]
    question_label: str | None
    left_out: bool
    """As ``PickOut.left_out``."""
    answered_by: PersonRef | None
    """As ``PickOut.answered_by``."""


class ContractRunOut(Schema):
    label: str
    """``Run 1``."""
    model: str
    """The alias, as ``SimRunOut.model``."""
    picked_for: list[str]
    """The systems whose figures come from this run."""


type NotHeld = Literal["too_few_runs", "no_agreement"]
type Half = Literal["as_is", "to_be"]


class RunFailure(Schema):
    """Why a run didn't pass (``core.cr.held.failure``): code's, from its stored kind
    and its own cells; never the failure's text, an exception's message or a trace."""

    kind: str
    """The stored kind: ``provider_error``, ``schema_invalid``, ``execution``; a gate's
    kind; ``unknown`` on an old row stored not ``ok`` with no failure."""
    words: str
    """Code's fixed line for the kind, business-readable."""
    half: Half | None = None
    """The program that failed, today's or the changed one; null for both or unknown."""
    records: int | None = Field(default=None, ge=0)
    """``execution``: the records a call errored on; null when none errored."""
    of: int | None = Field(default=None, ge=0)
    """``execution``: the records it was given on that system."""
    error_class: str | None = None
    """``execution``: the first error's exception class name (``KeyError``) only."""
    check: str | None = None
    """The check that refused: ``trace`` (``execution``, check 4), or
    ``as_is_reads_proposed`` (``schema_invalid``)."""
    object: str | None = None
    """``as_is_reads_proposed``: the proposed object today's code read."""


class Held(Schema):
    """Whether the simulation held (``core.cr.held``): computed on read."""

    held: bool
    reason: NotHeld | None
    """``too_few_runs`` or ``no_agreement``; null when it held."""
