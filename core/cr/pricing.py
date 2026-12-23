"""What a question's options do, from the current simulation (ADR 0012 §8.7). Pure:
``prototype`` reruns each run's to-be code with each option's value (the sweep, in the
sandbox) and ``options.price`` stores what ``consequences`` makes of it on the options.
Every figure is a sandbox output or a count code makes here; nothing is priced at ask
time, and before a run every rank is 0, so ``seq`` breaks the tie.

The engine's ``money`` stays for seeded projects: the spread of the options' payouts.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter

from core.agents.protolab import pick
from core.agents.protolab.output_checks import unit_in
from core.agents.protolab.schemas import Frame, Matrix, Outputs, Run, RunCell, Scalar
from core.cr.tab_schemas import Priced, PricedCase
from core.db.cr_rows import SimulationRow

MAX_OPTIONS = 6
"""Options priced per question (§8.7): the ones past it stay unpriced."""
MAX_SCENARIOS = 50
"""Scenarios the sweep runs per option (40 generated plus 10 kept): with 6 options and
k = 3, at most 900 sandbox calls a question. ``prototype`` caps its sweep with both."""
MAX_CASES = 3
"""The differing cases a close call's reading names with its figure (§12.8)."""

_RUNS = TypeAdapter(list[Run])
type Rank = tuple[float, float]
"""The share of records the options change, then their relative spread."""


class Swept(BaseModel):
    """One sandbox call of the sweep: one run's to-be code on one scenario, with the
    question's param at one option's value (the frame's ``by_option``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: str
    """The question's label, as the frame's ``{question}`` source names it."""
    option: str
    run: int
    scenario: str
    system: str
    outputs: Outputs | None
    """Null when the call failed."""


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _priced_output(frame: Frame) -> str:
    """The first numeric output, else the first."""
    numeric = [o.name for o in frame.outputs if o.type in {"int", "decimal"}]
    return numeric[0] if numeric else frame.outputs[0].name


def hero(frame: Frame) -> str:
    """The scenario a figure is shown on: the first normal one, else the first."""
    normal = [s.id for s in frame.scenarios if s.kind == "normal"]
    return normal[0] if normal else frame.scenarios[0].id


def _baseline(matrix: Matrix, scenario: str, output: str) -> Scalar:
    """The simulation's own figure (the param at its frame value): the shown cell's
    to-be (the picked run's) on the hero scenario and the first system."""
    system = matrix.systems[0].id
    for cell in matrix.cells:
        if (cell.scenario, cell.system) == (scenario, system):
            return (cell.to_be or {}).get(output)
    return None


def _changed(
    by_option: Mapping[str, Mapping[tuple[int, str, str], Outputs]],
    picks: Mapping[str, int],
) -> float:
    """The share of scenarios whose picked outputs (each system's run, ``picks``)
    differ between the options on any system. A failed call compares nothing: it
    isn't an outcome."""
    keys = {
        (sc, sy)
        for got in by_option.values()
        for (r, sc, sy) in got
        if r == picks.get(sy, 0)
    }
    changed: set[str] = set()
    scenarios: set[str] = set()
    for scenario, system in keys:
        k = picks.get(system, 0)
        found = [got.get((k, scenario, system)) for got in by_option.values()]
        if any(f is None for f in found):
            continue
        scenarios.add(scenario)
        if any(f != found[0] for f in found):
            changed.add(scenario)
    return len(changed) / len(scenarios) if scenarios else 0.0


def consequences(
    row: SimulationRow | None, question: str, swept: Sequence[Swept]
) -> dict[str, Priced] | None:
    """Each swept option of ``question`` (the first ``MAX_OPTIONS``): its figure on the
    hero scenario (the first system's picked run's), its spread across the runs, and
    the question's changed share and relative spread. Null before an ``ok``
    simulation, or with nothing swept."""
    if row is None or row.outcome != "ok" or row.frame is None or row.cells is None:
        return None
    frame, matrix = Frame.model_validate(row.frame), Matrix.model_validate(row.cells)
    by_option: dict[str, dict[tuple[int, str, str], Outputs]] = {}
    for s in swept:
        if s.question != question or s.outputs is None:
            continue
        if s.option in by_option or len(by_option) < MAX_OPTIONS:
            by_option.setdefault(s.option, {})[(s.run, s.scenario, s.system)] = (
                s.outputs
            )
    if not by_option or not matrix.systems:
        return None
    output, scenario, system = _priced_output(frame), hero(frame), matrix.systems[0].id
    spec = next(o for o in frame.outputs if o.name == output)
    picks = pick.picked(row)
    k = picks.get(system, 0)
    share = _changed(by_option, picks)
    figures: dict[str, Scalar] = {}
    units: dict[str, str | None] = {}
    spreads: dict[str, float | None] = {}
    for option, got in by_option.items():
        at = got.get((k, scenario, system))
        figures[option] = at.get(output) if at else None
        units[option] = unit_in(
            spec, at
        )  # each record's own currency, where it has one
        values = [
            n
            for (_, sc, sy), outs in got.items()
            if sc == scenario and sy == system
            if (n := _number(outs.get(output))) is not None
        ]
        spreads[option] = max(values) - min(values) if values else None
    numbers = [n for f in figures.values() if (n := _number(f)) is not None]
    base = _number(_baseline(matrix, scenario, output)) or 0
    relative = (max(numbers) - min(numbers)) / max(abs(base), 1) if numbers else 0.0
    # Note: clamped for ordering; a zero baseline makes it raw units, not a ratio
    relative = min(relative, 1.0)
    return {
        option: Priced(
            figure=figures[option],
            unit=units[option],
            spread=spreads[option],
            changed_share=share,
            relative_spread=relative,
            simulation_id=row.id,
            fingerprint=row.fingerprint,
        )
        for option in by_option
    }


def _cell(run: Run, scenario: str, system: str) -> RunCell | None:
    return next(
        (c for c in run.cells if (c.scenario, c.system) == (scenario, system)), None
    )


def _side(cell: RunCell | None, to_be: bool) -> Outputs | None:
    if cell is None:
        return None
    return (cell.to_be if to_be else cell.as_is).outputs


def _priced_cell(
    runs: Sequence[Run], system: str, frame: Frame, scenarios: Sequence[str]
) -> tuple[str, str, bool] | None:
    """The first ``(scenario, output)`` whose to-be differs between the two runs, in
    the frame's order; the first whose as-is does only when no to-be differs. The flag
    says which side."""
    for to_be in (True, False):
        for scenario in scenarios:
            a, b = (_side(_cell(r, scenario, system), to_be) for r in runs)
            found = pick.outputs_differ(a, b, frame.outputs)
            if found:
                return scenario, found[0], to_be
    return None


def readings(row: SimulationRow | None, system: str) -> dict[str, Priced] | None:
    """A close call's two readings (§12.8), options ``"1"`` and ``"2"``: each run's
    figure on the first case and output whose to-be differs (``_priced_cell``), its
    unit, the share of the system's cases the runs differ on, and the two figures' gap
    over the picked run's as ``relative_spread``. ``spread`` is null: a reading is one
    run's figure, with no spread of its own. Null with no two-run ``ok`` row or no
    difference."""
    if row is None or row.outcome != "ok" or row.frame is None:
        return None
    frame, runs = Frame.model_validate(row.frame), _RUNS.validate_python(row.runs)
    if len(runs) != 2:
        return None
    found = pick.differing(runs[0], runs[1], system, frame.outputs)
    order = [s.id for s in frame.scenarios if s.id in found] + sorted(
        set(found) - {s.id for s in frame.scenarios}
    )
    at = _priced_cell(runs, system, frame, order)
    if at is None:
        return None
    scenario, output, to_be = at
    specs = {o.name: o for o in frame.outputs}
    sides = [_side(_cell(r, scenario, system), to_be) for r in runs]
    figures = [(s or {}).get(output) for s in sides]
    a, b = (_number(f) for f in figures)
    ran = [{c.scenario for c in r.cells if c.system == system} for r in runs]
    both = len(ran[0] & ran[1])
    share = len(found) / max(both, 1)
    differing = [hit for s in order if (hit := _priced_cell(runs, system, frame, [s]))][
        :MAX_CASES
    ]
    base = [a, b][pick.picked(row).get(system, 0)] or 0
    gap = abs(a - b) if a is not None and b is not None else 0
    return {
        str(i + 1): Priced(
            figure=figure,
            unit=unit_in(specs[output], sides[i]),
            spread=None,
            changed_share=min(share, 1.0),
            relative_spread=min(gap / max(abs(base), 1), 1.0),
            simulation_id=row.id,
            fingerprint=row.fingerprint,
            cases=[
                PricedCase(
                    scenario=s,
                    output=out,
                    figure=(_side(_cell(runs[i], s, system), side) or {}).get(out),
                    unit=unit_in(specs[out], _side(_cell(runs[i], s, system), side)),
                    to_be=side,
                )
                for s, out, side in differing
            ],
            differ=len(found),
            of=both,
        )
        for i, figure in enumerate(figures)
    }


def visible(raw: JsonValue, fingerprint: str | None) -> Priced | None:
    """An option's stored ``priced``, if it is from the CR's current fingerprint."""
    stored = raw.get("priced") if isinstance(raw, dict) else None
    if not isinstance(stored, dict) or stored.get("fingerprint") != fingerprint:
        return None
    return Priced.model_validate(stored)


def rank(options: Sequence[JsonValue], fingerprint: str | None) -> Rank:
    """The question's unit-free rank from its current figures; ``(0, 0)`` before a run
    or when they're from an earlier version."""
    found = [p for o in options if (p := visible(o, fingerprint))]
    if not found:
        return 0.0, 0.0
    return found[0].changed_share, found[0].relative_spread


def money(options: Sequence[JsonValue]) -> int:
    """The engine's money at stake on a seeded project: the gap between the options'
    payouts, 0 with no figures."""
    payouts: list[int] = []
    for raw in options:
        paid = raw.get("consequence") if isinstance(raw, dict) else None
        cents = paid.get("payout_cents") if isinstance(paid, dict) else None
        if isinstance(cents, int):
            payouts.append(cents)
    return max(payouts) - min(payouts) if payouts else 0
