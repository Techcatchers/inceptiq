"""Simulate (ADR 0004 §6, §7): a project's examples with their readings, stateless
engine runs, and the behaviour the decisions add up to. Every figure is the engine's;
nothing feeds it from LOGIQ (0.10.0: its options set no engine rule), so a decision
with no stored rule leaves the behaviour unpriced. A kept record (ADR 0012 §4) is
never an engine input. On a CR with no examples the behaviour is the current
simulation's (``simulated``, ADR 0012 §8.7), every figure a sandbox output.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, JsonValue, NonNegativeInt

from core.agents.protolab.cells import CLOSE_CALL, split
from core.agents.protolab.schemas import Frame, Matrix
from core.cr import held
from core.cr.approved import approval
from core.cr.bundle import CODE_KEY, KEPT, Bundle, label
from core.cr.contract_schemas import ExcludedScenario, Outcome
from core.cr.pick_schemas import Held
from core.cr.question_states import IN_FORCE, SETTLED
from core.cr.question_view import decision_out
from core.cr.schemas import Schema
from core.cr.tab_schemas import BehaviourOut, DecisionLine, SimulatedBehaviourOut
from core.db.cr_rows import DecisionRow, ExampleRow, QuestionRow, SimulationRow
from core.engine.payout import compute
from core.engine.schemas import Payout, Rules, Scenario

MAX_RUNS = 50
READING_A = Rules(
    policy_by="close", amount="original", credits="none", threshold="none"
)
"""What the request says on its face (ADR 0004 §6): options and decisions override it."""


class Reading(Schema):
    """One interpretation of the requirement, run on this example: A to D."""

    id: str
    title: str
    note: str | None
    """The line under the title: "What the rep expected"."""
    rules: Rules
    payout: Payout
    as_is: bool
    """This reading is what the systems pay today (D for CR-1042)."""
    delta_cents: int | None
    """This reading's payout less the as-is reading's on the same example, from the
    engine; negative pays less. Null when the project has no as-is reading."""


class Today(Schema):
    """What the system of record pays today, when it was read."""

    payout_cents: NonNegativeInt
    source: str
    """The connection it was read from."""
    at: AwareDatetime


class ExampleOut(Schema):
    id: str
    """A deal ID such as ``DL-4471``."""
    kind: Literal["normal", "boundary", "exception"]
    title: str
    inputs: Scenario
    readings: list[Reading]
    exercises: list[str]
    """The decision keys the example tests."""
    today: Today | None
    """Null until a plugin reads the system of record."""
    source: str
    """Where the inputs came from: the synthetic seed, for now."""
    computed_at: AwareDatetime
    """When the engine ran these readings: "Every payout computed by the engine · 10:31"."""


class RunIn(Schema):
    example_id: str
    rules: Rules


class SimulationIn(Schema):
    runs: Annotated[list[RunIn], Field(min_length=1, max_length=MAX_RUNS)]


class Result(Schema):
    example_id: str
    rules: Rules
    payout: Payout


class SimulationOut(Schema):
    results: list[Result]
    """In the order of the runs."""
    at: AwareDatetime
    """When the engine ran: "Every payout computed by the engine · 10:31:02"."""


class UnknownExampleError(Exception):
    """A run names an example the project doesn't have."""


def engine(rows: Sequence[ExampleRow]) -> list[ExampleRow]:
    """The engine's inputs: every example but a person's kept record."""
    return [row for row in rows if row.kind != KEPT]


def scenario(row: ExampleRow) -> Scenario:
    return Scenario.model_validate(row.inputs)


def marked(
    rows: Sequence[ExampleRow], mark: Literal["as_is", "forecast"]
) -> Rules | None:
    """The rules of the first reading carrying ``mark``, if any."""
    for row in engine(rows):
        for raw in row.readings:
            if isinstance(raw, dict) and raw.get(mark) is True:
                return Rules.model_validate(raw["rules"])
    return None


def as_is(rows: Sequence[ExampleRow]) -> Rules | None:
    """The rules of the reading marked as what the systems pay today, if any."""
    return marked(rows, "as_is")


def example_out(row: ExampleRow, today: Rules | None, at: datetime) -> ExampleOut:
    """The example with each reading run by the engine, and its difference from the
    as-is reading (``today``) on the same example.

    Raises:
        NoPolicyError, RuleError: a reading the engine can't run.
    """
    given = scenario(row)
    baseline = compute(given, today).payout_cents if today else None
    readings: list[Reading] = []
    for raw in row.readings:
        if not isinstance(raw, dict):
            continue
        rules = Rules.model_validate(raw["rules"])
        note = raw.get("note")
        payout = compute(given, rules)
        readings.append(
            Reading(
                id=str(raw["id"]),
                title=str(raw["title"]),
                note=note if isinstance(note, str) else None,
                rules=rules,
                payout=payout,
                as_is=raw.get("as_is") is True,
                delta_cents=None
                if baseline is None
                else payout.payout_cents - baseline,
            )
        )
    kind: Literal["normal", "boundary", "exception"] = row.kind  # pyright: ignore[reportAssignmentType]
    return ExampleOut(
        id=row.id,
        kind=kind,
        title=row.title,
        inputs=given,
        readings=readings,
        exercises=list(row.exercises),
        today=None,
        source=row.source,
        computed_at=at,
    )


def run(rows: Sequence[ExampleRow], runs: Sequence[RunIn]) -> list[Result]:
    """Recompute ``runs``; nothing is stored.

    Raises:
        UnknownExampleError: a run names an example not in ``rows``.
        NoPolicyError, RuleError: a reading the engine can't run.
    """
    by_id = {row.id: row for row in engine(rows)}
    results: list[Result] = []
    for item in runs:
        if item.example_id not in by_id:
            msg = f"no example {item.example_id!r} in this project"
            raise UnknownExampleError(msg)
        payout = compute(scenario(by_id[item.example_id]), item.rules)
        results.append(
            Result(example_id=item.example_id, rules=item.rules, payout=payout)
        )
    return results


def hero(rows: Sequence[ExampleRow]) -> ExampleRow | None:
    """The example options and the behaviour are priced on: the first normal one with
    readings, else the first normal one."""
    normal = [row for row in engine(rows) if row.kind == "normal"]
    return next((row for row in normal if row.readings), normal[0] if normal else None)


def reading_a(row: ExampleRow) -> Rules:
    for raw in row.readings:
        if isinstance(raw, dict) and raw.get("id") == "A":
            return Rules.model_validate(raw["rules"])
    return READING_A


def merged(base: Rules, override: Mapping[str, JsonValue] | None) -> Rules:
    return Rules.model_validate(base.model_dump() | dict(override or {}))


def _same_as(row: ExampleRow, payout: Payout) -> str | None:
    """The first reading of ``row`` the engine pays exactly like ``payout``: same
    policy, basis, rate and amount."""
    key = (
        payout.policy_version,
        payout.basis_cents,
        payout.rate_bp,
        payout.payout_cents,
    )
    given = scenario(row)
    for raw in row.readings:
        if isinstance(raw, dict):
            paid = compute(given, Rules.model_validate(raw["rules"]))
            if (
                paid.policy_version,
                paid.basis_cents,
                paid.rate_bp,
                paid.payout_cents,
            ) == key:
                return str(raw["id"])
    return None


def _in_force(bundle: Bundle) -> list[tuple[QuestionRow, DecisionRow]]:
    """The settled behaviour questions with their decisions in force: a stated rule is
    in force here until its department differs."""
    return [
        (q, d)
        for q in bundle.questions
        if q.status in SETTLED and not q.key.startswith(CODE_KEY)
        if (d := bundle.decisions.get(q.decision_id or "")) and d.status in IN_FORCE
    ]


def _line(bundle: Bundle, question: QuestionRow, decision: DecisionRow) -> DecisionLine:
    return DecisionLine(
        label=label(question), key=question.key, decision=decision_out(bundle, decision)
    )


def _blocked(bundle: Bundle) -> bool:
    return any(q.blocking and q.status not in SETTLED for q in bundle.questions)


def behaviour(bundle: Bundle) -> BehaviourOut | None:
    """The decisions as one reading, run on the hero example; null until every blocking
    question is settled (a stated answer counts), or with no example to run."""
    row = hero(bundle.examples)
    if row is None or bundle.cr.fingerprint is None or _blocked(bundle):
        return None
    rules = reading_a(row)
    lines: list[DecisionLine] = []
    unpriced: list[str] = []
    for question, decision in _in_force(bundle):
        if decision.rules is None or question.detector == CLOSE_CALL:
            # "Other", a close call's ``{run}``, or any answer to a LOGIQ question
            # since 0.10.0: no engine rule, so no figure (Approve refuses it)
            unpriced.append(label(question))
        else:
            rules = merged(rules, decision.rules)
        lines.append(_line(bundle, question, decision))
    payout = None if unpriced else compute(scenario(row), rules)
    return BehaviourOut(
        fingerprint=bundle.cr.fingerprint,
        statement=None,
        rules=rules,
        example_id=row.id,
        payout=payout,
        unpriced=unpriced,
        reading_id=_same_as(row, payout) if payout else None,
        decisions=lines,
        approval=approval(bundle),
    )


def outcomes(row: SimulationRow) -> tuple[list[Outcome], list[ExcludedScenario]]:
    """Each scenario's to-be outputs, the first system's shown cell (its picked run's);
    a scenario the runs split on (``cells.split``), or with no output, is left out
    with its reason (§4)."""
    if row.frame is None or row.cells is None:
        return [], []
    frame, matrix = Frame.model_validate(row.frame), Matrix.model_validate(row.cells)
    first = matrix.systems[0].id if matrix.systems else None
    kept: list[Outcome] = []
    left: list[ExcludedScenario] = []
    for scenario in frame.scenarios:
        cells = [c for c in matrix.cells if c.scenario == scenario.id]
        main = next((c for c in cells if c.system == first), None)
        if any(split(c) for c in cells):
            left.append(
                ExcludedScenario(scenario=scenario.id, reason="The models disagree")
            )
        elif main is None or main.to_be is None:
            left.append(ExcludedScenario(scenario=scenario.id, reason="No output"))
        else:
            kept.append(Outcome(scenario=scenario.id, outputs=main.to_be))
    return kept, left


def unheld(bundle: Bundle) -> Held | None:
    """The current ``ok`` simulation's verdict when it didn't hold (``held``): nothing
    is offered for approval from it. None when it held, or with no ``ok`` simulation at
    this fingerprint (``simulating`` tells that one apart)."""
    if bundle.simulation is None:
        return None
    found = held.held(bundle.simulation)
    return None if found.held else found


def simulated(bundle: Bundle) -> SimulatedBehaviourOut | None:
    """The behaviour from the current ``ok`` simulation; null until every blocking
    question is settled, before one ran at this fingerprint, or when it didn't hold
    (``unheld``)."""
    row = bundle.simulation
    fp = bundle.cr.fingerprint
    if row is None or row.frame is None or fp is None or _blocked(bundle):
        return None
    if unheld(bundle) is not None:
        return None
    kept, left = outcomes(row)
    return SimulatedBehaviourOut(
        fingerprint=fp,
        simulation_id=row.id,
        statement=Frame.model_validate(row.frame).statement,
        outcomes=kept,
        excluded=left,
        decisions=[_line(bundle, q, d) for q, d in _in_force(bundle)],
        approval=approval(bundle),
    )


def simulating(bundle: Bundle) -> bool:
    """No examples, every blocking decision in, and no ``ok`` simulation at this
    fingerprint yet: Approve waits for PROTOLAB (ADR 0012 §8.2)."""
    return (
        hero(bundle.examples) is None
        and bundle.simulation is None
        and not _blocked(bundle)
    )


def approvable(bundle: Bundle) -> BehaviourOut | SimulatedBehaviourOut | None:
    """What Approve reads: the engine's on a project with examples to run (seeded),
    otherwise the simulation's. Nothing while the current ``ok`` simulation didn't
    hold (``unheld``), on either path: its contract is built from that simulation;
    nor while the newest simulation is open (§12.15 f)."""
    if unheld(bundle) is not None or is_open(bundle):
        return None
    return behaviour(bundle) if hero(bundle.examples) else simulated(bundle)


def is_open(bundle: Bundle) -> bool:
    """A simulation of the CR still running or evaluating, at any fingerprint (ADR
    0012 §12.15 f): nothing is approvable while one is, not even an earlier ``ok``
    run. The newest at the fingerprint counts too, for a bundle built without
    ``open`` (a test's)."""
    newest = bundle.newest
    return bundle.open is not None or (newest is not None and newest.outcome is None)
