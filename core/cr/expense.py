"""Finance's card on Simulate (ADR 0008 §2): what the behaviour does to commission
expense against the Forecast reading, over the project's normal examples. Boundary and
exception examples are constructed edge cases, so they're left out. Every figure is
the engine's, in integer cents; nothing is stored.

On a CR with no examples (ADR 0012 §8.7): ``simulated`` shows the
current simulation's as-is against its to-be, only when an output is money (integer
cents: type ``int``, unit ``<ISO currency> cents``) and the CR's cited facts say it
books commission expense; otherwise null, which the route answers as no card.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, NonNegativeInt

from core.agents.protolab.pick import MONEY_UNIT
from core.agents.protolab.schemas import Frame, Matrix, Outputs
from core.cr import simulate
from core.cr.bundle import Bundle, reporting_fact
from core.cr.contract_schemas import Outcome
from core.cr.schemas import Fingerprint, Schema
from core.db.cr_rows import ExampleRow, SimulationRow
from core.engine.payout import NoPolicyError, RuleError, compute
from core.engine.schemas import Payout, Rules

REPORTING = "risk.financial_reporting"
"""The area whose department sees the card: who books commission expense."""


def visible_to(bundle: Bundle, person: uuid.UUID) -> bool:
    """The requester always; else a member of the department the Matcher picked for
    financial reporting in this project; nobody else when it matched none (none,
    ambiguous or never picked). App roles never come into it."""
    if person == bundle.cr.owner_id:
        return True
    pick = bundle.areas.get(REPORTING)
    member = bundle.people.get(person)
    return (
        pick is not None
        and pick.department is not None
        and member is not None
        and pick.department.id in member.departments
    )


class ExpenseLine(Schema):
    example_id: str
    title: str
    today: Payout
    """Under the baseline (Forecast) rules."""
    behaviour: Payout | None
    """Null when the engine refuses the behaviour's reading on this example, or a
    decision has no rule yet."""
    error: str | None
    """Why ``behaviour`` is null."""
    delta_cents: int | None
    """Behaviour less today; negative books less."""


class ExpenseOut(Schema):
    kind: Literal["engine"] = "engine"
    fingerprint: Fingerprint
    baseline: Literal["forecast"]
    today_rules: Rules
    behaviour_rules: Rules
    lines: list[ExpenseLine]
    today_cents: NonNegativeInt
    behaviour_cents: NonNegativeInt | None
    """Null when any line's is: no total over a gap."""
    delta_cents: int | None
    computed_at: AwareDatetime


def _line(
    row: ExampleRow, today: Rules, behaviour: Rules, unpriced: str | None
) -> ExpenseLine:
    """One example under both rule sets.

    Raises:
        NoPolicyError, RuleError: the engine refuses the Forecast reading.
    """
    given = simulate.scenario(row)
    paid = compute(given, today)
    found, error = None, unpriced
    if error is None:
        try:
            found = compute(given, behaviour)
        except (NoPolicyError, RuleError) as refused:
            error = str(refused)
    return ExpenseLine(
        example_id=row.id,
        title=row.title,
        today=paid,
        behaviour=found,
        error=error,
        delta_cents=None if found is None else found.payout_cents - paid.payout_cents,
    )


def expense(bundle: Bundle, at: datetime) -> ExpenseOut | None:
    """The card; null until the behaviour can be shown, or with no Forecast reading:
    never a default baseline.

    Raises:
        NoPolicyError, RuleError: the engine refuses the Forecast reading.
    """
    shown = simulate.behaviour(bundle)
    today = simulate.marked(bundle.examples, "forecast")
    if shown is None or today is None:
        return None
    unpriced = (
        f"No figure for {', '.join(shown.unpriced)}: this project's examples aren't"
        " priced any more"
        if shown.unpriced
        else None
    )
    lines = [
        _line(row, today, shown.rules, unpriced)
        for row in bundle.examples
        if row.kind == "normal"
    ]
    today_cents = sum(line.today.payout_cents for line in lines)
    priced = [line.behaviour.payout_cents for line in lines if line.behaviour]
    behaviour_cents = sum(priced) if len(priced) == len(lines) else None
    return ExpenseOut(
        fingerprint=shown.fingerprint,
        baseline="forecast",
        today_rules=today,
        behaviour_rules=shown.rules,
        lines=lines,
        today_cents=today_cents,
        behaviour_cents=behaviour_cents,
        delta_cents=None if behaviour_cents is None else behaviour_cents - today_cents,
        computed_at=at,
    )


class SimulatedLine(Schema):
    scenario: str
    title: str
    today_cents: int | None
    """The as-is output, the first system's canonical run; null with none."""
    behaviour_cents: int | None
    """The behaviour's to-be output; null with none."""
    delta_cents: int | None


class SimulatedExpenseOut(Schema):
    kind: Literal["simulation"] = "simulation"
    fingerprint: Fingerprint
    simulation_id: str
    output: str
    """The money output the lines read."""
    unit: str
    """Its unit: ``USD cents``."""
    lines: Annotated[list[SimulatedLine], Field(min_length=1)]
    """The normal scenarios in the behaviour: one the runs disagree on is left out,
    as from the behaviour."""
    today_cents: int | None
    behaviour_cents: int | None
    """Null when any line's is: no total over a gap."""
    delta_cents: int | None
    computed_at: AwareDatetime


def _cents(outputs: Outputs | None, name: str) -> int | None:
    value = (outputs or {}).get(name)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _total(values: list[int | None]) -> int | None:
    return None if any(v is None for v in values) else sum(v or 0 for v in values)


def _books_expense(bundle: Bundle) -> bool:
    fact = reporting_fact(bundle.cr.facts)
    return isinstance(fact, dict) and fact.get("value") is True


def _sim_lines(
    row: SimulationRow, frame: Frame, outcomes: Sequence[Outcome], output: str
) -> list[SimulatedLine]:
    """Each normal scenario in the behaviour (``simulate.outcomes``): its as-is from the
    first system's canonical cell against its to-be outcome."""
    matrix = Matrix.model_validate(row.cells)
    first = matrix.systems[0].id if matrix.systems else None
    as_is = {c.scenario: c.as_is for c in matrix.cells if c.system == first}
    to_be = {o.scenario: o.outputs for o in outcomes}
    lines: list[SimulatedLine] = []
    for scenario in frame.scenarios:
        if scenario.kind != "normal" or scenario.id not in to_be:
            continue
        today = _cents(as_is.get(scenario.id), output)
        then = _cents(to_be[scenario.id], output)
        lines.append(
            SimulatedLine(
                scenario=scenario.id,
                title=scenario.title,
                today_cents=today,
                behaviour_cents=then,
                delta_cents=None if today is None or then is None else then - today,
            )
        )
    return lines


def simulated(bundle: Bundle, at: datetime) -> SimulatedExpenseOut | None:
    """The card from the current ``ok`` simulation; null (no card, no error) unless an
    output is money, the CR changes figures the business reports
    (``financial_reporting``), and a normal scenario is in the behaviour."""
    row = bundle.simulation
    shown = simulate.simulated(bundle)
    if row is None or row.frame is None or shown is None or not _books_expense(bundle):
        return None
    frame = Frame.model_validate(row.frame)
    money = [
        o
        for o in frame.outputs
        if o.type == "int"
        and MONEY_UNIT.match(o.unit or "")
        and o.currency is None  # each record's own currency: no total across them
    ]
    if not money:
        return None
    output, unit = money[0].name, money[0].unit or ""
    lines = _sim_lines(row, frame, shown.outcomes, output)
    if not lines:
        return None
    today = _total([line.today_cents for line in lines])
    then = _total([line.behaviour_cents for line in lines])
    return SimulatedExpenseOut(
        fingerprint=row.fingerprint,
        simulation_id=row.id,
        output=output,
        unit=unit,
        lines=lines,
        today_cents=today,
        behaviour_cents=then,
        delta_cents=None if today is None or then is None else then - today,
        computed_at=at,
    )
