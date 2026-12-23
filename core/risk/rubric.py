"""The risk rubric (PRD 03 §2, ADR 0004 §5): plain code, so the same evidence always
gives the same level. Pure: no I/O.

Impact is the highest **measured** impact factor and likelihood the half-up average of
the measured likelihood factors; the level comes from their product, and floors only
raise it. A factor with no source is left out and named in ``unmeasured``, never
defaulted, which keeps the level provisional.
"""

from collections.abc import Mapping, Sequence
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

type Label = Literal["Very Low", "Low", "Medium", "High", "Very High"]
"""Shown with its rank, 1 to 5: "4 · High"."""
type Phase = Literal["provisional", "final"]
type Factor = Literal[
    "money",
    "people",
    "systems",
    "criticality",
    "reversibility",
    "complexity",
    "open_answers",
    "test_gap",
    "defect_history",
    "coordination",
]
"""Impact's five factors, then likelihood's five (03 §2.2)."""
type ChangeType = Literal[
    "config_value",
    "logic_change",
    "new_capability",
    "additive_schema",
    "destructive_schema",
    "integration_change",
    "platform_change",
    "unknown",
    "not_a_change",
]

LABELS: tuple[Label, ...] = get_args(Label.__value__)
IMPACT: tuple[Factor, ...] = (
    "money",
    "people",
    "systems",
    "criticality",
    "reversibility",
)
LIKELIHOOD: tuple[Factor, ...] = (
    "complexity",
    "open_answers",
    "test_gap",
    "defect_history",
    "coordination",
)
type Bounds = tuple[int, int, int, int]
OPEN_ANSWER_BOUNDS: Bounds = (0, 2, 5, 9)
"""Open answers up to each bound score 1, 2, 3, 4; more score 5 (an org may set its own)."""
CODE_BOUNDS: Mapping[str, Bounds] = {
    "systems": (1, 2, 4, 6),
    "churn_365d": (2, 5, 12, 24),
    "call_sites": (2, 5, 10, 25),
    "test_gap": (0, 25, 50, 75),
    "defect_history": (0, 2, 5, 10),
    "coordination": (1, 2, 3, 4),
}
"""The code factors' default bounds (ADR 0007 §4), uncalibrated: an org may set its
own in ``org.settings["risk_thresholds"]``, as for open answers."""
TYPE_FLOOR: dict[ChangeType, Label | None] = {
    "config_value": "Very Low",
    "logic_change": "Low",
    "new_capability": "Medium",
    "additive_schema": "Medium",
    "destructive_schema": "High",
    "integration_change": "Medium",
    "platform_change": "Very High",
    "unknown": None,
    "not_a_change": None,
}
REVERSIBILITY: dict[ChangeType, int | None] = {
    "config_value": 1,
    "logic_change": 2,
    "new_capability": 2,
    "additive_schema": 3,
    "destructive_schema": 4,
    "integration_change": 3,
    "platform_change": 5,
    "unknown": None,
    "not_a_change": None,
}
DURATION: dict[ChangeType, str] = {
    "config_value": "days",
    "logic_change": "1-3 weeks",
    "new_capability": "weeks",
    "additive_schema": "weeks",
    "destructive_schema": "1-3 months",
    "integration_change": "weeks",
    "platform_change": "months to years",
    "unknown": "unknown",
    "not_a_change": "unknown",
}


class Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Fact(Value):
    """One of LOGIQ's four cited facts: true only with a quote from the request."""

    value: bool
    quote: str | None = None


class CodeEvidence(Value):
    """Raw counts over the impact set (ADR 0007 §4). ``None`` is unmeasured, never 0."""

    systems: int | None = Field(default=None, ge=0)
    """Code connections holding at least one impact-set file."""
    churn_365d: int | None = Field(default=None, ge=0)
    """The largest file churn in a year."""
    call_sites: int | None = Field(default=None, ge=0)
    """The largest call-site count of a chosen function."""
    test_gap: int | None = Field(default=None, ge=0, le=100)
    """The percentage of files no test touches."""
    defect_history: int | None = Field(default=None, ge=0)
    """Fix commits in a year, summed."""
    coordination: int | None = Field(default=None, ge=0)
    """Distinct owning teams."""


class Evidence(Value):
    change_type: ChangeType
    employee_pay: Fact = Fact(value=False)
    financial_reporting: Fact = Fact(value=False)
    customer_visible: Fact = Fact(value=False)
    sensitive_attribute: Fact = Fact(value=False)
    open_answers: int = Field(ge=0)
    """Open or assumed answers: questions neither confirmed nor reused."""
    failed_reads: int = Field(default=0, ge=0)
    """Repos that failed or were blocked from reading: any at all raises the level one
    step (03 §2.3), however many."""
    open_answer_bounds: Bounds = OPEN_ANSWER_BOUNDS
    code: CodeEvidence = CodeEvidence()
    code_bounds: Mapping[str, Bounds] = CODE_BOUNDS


class Driver(Value):
    factor: Factor
    score: int = Field(ge=1, le=5)
    evidence: str


class Floor(Value):
    floor: str
    at_least: Label
    reason: str
    area: str | None = None
    """``routing.FLOOR_AREAS``' area: a floor that fires brings in the department LOGIQ's
    Matcher picked for it (ADR 0014 §4); none for a change-type floor."""


class Assessment(Value):
    impact: int
    likelihood: int
    score: int
    level: Label
    rank: int
    """1 (Very Low) to 5 (Very High)."""
    phase: Phase
    drivers: tuple[Driver, ...]
    """The highest measured factors, at most 3."""
    floors: tuple[Floor, ...]
    unmeasured: tuple[Factor, ...]
    duration_estimate: str


def half_up(numerator: int, denominator: int) -> int:
    return (numerator + denominator // 2) // denominator


def level_for(score: int) -> Label:
    """03 §2.2: ≤4 Very Low, 5-8 Low, 9-12 Medium, 15-16 High, 20-25 Very High."""
    bounds: tuple[tuple[int, Label], ...] = (
        (4, "Very Low"),
        (8, "Low"),
        (12, "Medium"),
        (16, "High"),
    )
    for bound, label in bounds:
        if score <= bound:
            return label
    return "Very High"


def _criticality(evidence: Evidence) -> Driver:
    if evidence.financial_reporting.value:
        why = "It changes figures in the financial statements"
        return Driver(factor="criticality", score=5, evidence=why)
    if evidence.sensitive_attribute.value:
        why = "A sensitive attribute is regulated"
        return Driver(factor="criticality", score=5, evidence=why)
    if evidence.customer_visible.value:
        why = "Customers can see it"
        return Driver(factor="criticality", score=3, evidence=why)
    return Driver(factor="criticality", score=1, evidence="Internal only")


def bounded(count: int, bounds: Bounds) -> int:
    """The score of ``count``: 1 up to the first bound, …, 4 up to the last, else 5."""
    return next((rank for rank, b in enumerate(bounds, 1) if count <= b), 5)


def _open_answers(evidence: Evidence) -> Driver:
    count = evidence.open_answers
    score = bounded(count, evidence.open_answer_bounds)
    return Driver(factor="open_answers", score=score, evidence=f"{count} open answers")


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _complexity(code: CodeEvidence, bounds: Mapping[str, Bounds]) -> Driver | None:
    """The higher score of the largest churn and the largest call-site count."""
    parts: list[tuple[int, str]] = []
    if code.churn_365d is not None:
        why = f"A file changed {_plural(code.churn_365d, 'time', 'times')} in a year"
        parts.append((bounded(code.churn_365d, bounds["churn_365d"]), why))
    if code.call_sites is not None:
        why = f"A function has {_plural(code.call_sites, 'call site', 'call sites')}"
        parts.append((bounded(code.call_sites, bounds["call_sites"]), why))
    if not parts:
        return None
    score, why = max(parts, key=lambda part: part[0])
    return Driver(factor="complexity", score=score, evidence=why)


def _code(evidence: Evidence) -> list[Driver]:
    """The code factors that were measured (ADR 0007 §4)."""
    code, bounds = evidence.code, evidence.code_bounds
    counts: tuple[tuple[Factor, int | None, str], ...] = (
        ("systems", code.systems, "Systems the change touches: {}"),
        ("test_gap", code.test_gap, "{}% of the files have no test"),
        ("defect_history", code.defect_history, "Fix commits in a year: {}"),
        ("coordination", code.coordination, "Owning teams: {}"),
    )
    out = [
        Driver(
            factor=factor,
            score=bounded(count, bounds[factor]),
            evidence=text.format(count),
        )
        for factor, count, text in counts
        if count is not None
    ]
    if (complexity := _complexity(code, bounds)) is not None:
        out.append(complexity)
    return out


def _measured(evidence: Evidence) -> list[Driver]:
    measured = [_criticality(evidence), _open_answers(evidence), *_code(evidence)]
    if (reversible := REVERSIBILITY[evidence.change_type]) is not None:
        why = f"A {evidence.change_type.replace('_', ' ')} undoes with effort {reversible}"
        measured.append(Driver(factor="reversibility", score=reversible, evidence=why))
    return measured


def _floors(evidence: Evidence) -> list[Floor]:
    floors: list[Floor] = []
    if (type_floor := TYPE_FLOOR[evidence.change_type]) is not None:
        why = f"A {evidence.change_type.replace('_', ' ')} is at least {type_floor}"
        floors.append(Floor(floor="change_type", at_least=type_floor, reason=why))
    if evidence.employee_pay.value:
        floors.append(
            Floor(
                floor="employee_pay",
                at_least="Medium",
                reason="It changes what employees are paid, under wage law",
                area="risk.employee_pay",
            )
        )
    if evidence.financial_reporting.value:
        floors.append(
            Floor(
                floor="financial_reporting",
                at_least="High",
                reason="It changes figures reported in the financial statements",
                area="risk.financial_reporting",
            )
        )
    if evidence.sensitive_attribute.value:
        floors.append(
            Floor(
                floor="sensitive_attribute",
                at_least="High",
                reason="A sensitive attribute in a targeted segment",
                area="risk.sensitive_attribute",
            )
        )
    return floors


def _raise(level: Label, floors: Sequence[Floor], failed_reads: int) -> Label:
    rank = max([LABELS.index(level), *(LABELS.index(f.at_least) for f in floors)])
    if failed_reads > 0:
        rank = min(rank + 1, len(LABELS) - 1)
    return LABELS[rank]


def assess(evidence: Evidence) -> Assessment:
    """Score the evidence. Every level here is provisional while money and people have
    no source; the code factors count once the CR is explored."""
    measured = _measured(evidence)
    by_factor = {driver.factor: driver for driver in measured}
    impact = max(by_factor[f].score for f in IMPACT if f in by_factor)
    likely = [by_factor[f].score for f in LIKELIHOOD if f in by_factor]
    likelihood = half_up(sum(likely), len(likely))
    score = impact * likelihood
    floors = _floors(evidence)
    level = _raise(level_for(score), floors, evidence.failed_reads)
    unmeasured: tuple[Factor, ...] = tuple(
        f for f in (*IMPACT, *LIKELIHOOD) if f not in by_factor
    )
    order = (*IMPACT, *LIKELIHOOD)
    drivers = sorted(measured, key=lambda d: (-d.score, order.index(d.factor)))
    return Assessment(
        impact=impact,
        likelihood=likelihood,
        score=score,
        level=level,
        rank=LABELS.index(level) + 1,
        # 03 §2.3: an unreadable system, or one read but not linked (ADR 0016 §3),
        # keeps the level provisional as well as raising it
        phase="provisional" if unmeasured or evidence.failed_reads else "final",
        drivers=tuple(drivers[:3]),
        floors=tuple(floors),
        unmeasured=unmeasured,
        duration_estimate=DURATION[evidence.change_type],
    )
