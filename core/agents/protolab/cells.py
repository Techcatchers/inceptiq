"""The k runs compared, by code (ADR 0012 §4, §3 check 5, §3b): each scenario-by-system
cell's votes and agreement, the canonical run, whether an alternative changes the
to-be (check 5), and whether the runs' to-be read the same proposed structure.
Pure: the sandbox's outputs come in, nothing is called."""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation

from core.agents.protolab.checks import same
from core.agents.protolab.schemas import (
    Assumed,
    Cell,
    Dissent,
    Frame,
    FromDecision,
    FromQuestion,
    Outputs,
    Run,
    RunCell,
    Scalar,
    Traces,
    agreement,
)

type Where = tuple[str, str]
"""A cell: ``(scenario, system)``."""


def number(value: Scalar) -> Decimal | None:
    """A finite number, from an int, float or numeric text; None otherwise."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        found = Decimal(value.strip() if isinstance(value, str) else repr(value))
    except InvalidOperation:
        return None
    return found if found.is_finite() else None


def _norm(value: Scalar) -> Scalar:
    """Numbers as one canonical text, so 1800000 and "1800000.00" vote together."""
    found = number(value)
    return value if found is None else format(found.normalize(), "f")


CLOSE_CALL = "close_call"
"""Two runs' cell mark for a close call nobody decided, and the detector of the
question that asks it (ADR 0012 §12.8): one name for both."""
SPLIT = frozenset({"disagree", CLOSE_CALL})
"""The marks nobody decided: k = 3's ``disagree`` and two runs' ``close_call``."""


def split(cell: Cell) -> bool:
    """A cell the runs split on, that no one chose: it is never priced, pinned or
    passed (left out of the outcomes, not run by conformance)."""
    return cell.agreement in SPLIT


def key(cell: RunCell) -> str | None:
    """What a run says for a cell, as one comparable value; None when a call failed or
    the run's logic for that system was refused."""
    if cell.refused or cell.as_is.outputs is None or cell.to_be.outputs is None:
        return None
    both = [
        {k: _norm(v) for k, v in sorted(o.items())}
        for o in (cell.as_is.outputs, cell.to_be.outputs)
    ]
    return json.dumps(both, sort_keys=True)


def alternatives(frame: Frame, claim: str) -> list[tuple[str, list[Scalar]]]:
    """The params a claim (a param name or a decision label) names, each with the
    other values it may take: its options' values, or its assumed alternatives."""
    out: list[tuple[str, list[Scalar]]] = []
    for p in frame.params:
        src = p.source
        values: list[Scalar] = []
        if isinstance(src, Assumed):
            values = list(src.assumed)
        elif isinstance(src, FromQuestion | FromDecision) and src.by_option:
            values = list(src.by_option.values())
        label = getattr(src, "question", None) or getattr(src, "decision", None)
        if claim in (p.name, label):
            others: list[Scalar] = []
            for v in values:  # one each, as code compares them: 0.1 and "0.10" alike
                if not any(same(v, seen) for seen in [p.value, *others]):
                    others.append(v)
            if others:
                out.append((p.name, others))
    return out


def by_cell(runs: Sequence[Run]) -> dict[Where, list[RunCell | None]]:
    """Each cell's run cells, one slot per run (None where a run has none)."""
    found: dict[Where, list[RunCell | None]] = {}
    for index, run in enumerate(runs):
        for c in run.cells:
            found.setdefault((c.scenario, c.system), [None] * len(runs))[index] = c
    return found


def _votes(slots: Sequence[RunCell | None]) -> tuple[str | None, int, int]:
    """The majority's key (None without one), its votes and how many runs ran."""
    keys = [k for s in slots if s is not None and (k := key(s)) is not None]
    if not keys:
        return None, 0, 0
    top, votes = Counter(keys).most_common(1)[0]
    return (top if votes >= 2 else None), votes, len(keys)


def canonical(runs: Sequence[Run]) -> int | None:
    """The run that matches the majority on the most cells, then the first that passed
    every check; None when no run returned a cell."""
    cells = by_cell(runs)
    matches = [0] * len(runs)
    ran = [False] * len(runs)
    for slots in cells.values():
        top = _votes(slots)[0]
        for index, s in enumerate(slots):
            k = key(s) if s is not None else None
            ran[index] |= k is not None
            matches[index] += k is not None and k == top
    if not any(ran):
        return None
    best = max(m for m, r in zip(matches, ran, strict=True) if r)
    tied = [i for i in range(len(runs)) if ran[i] and matches[i] == best]
    return next((i for i in tied if runs[i].ok), tied[0])


def _shown(
    slots: Sequence[RunCell | None], top: str | None, chosen: int
) -> RunCell | None:
    """The run cell a cell shows: the majority's (the chosen run's when it is in it),
    else the chosen run's when it ran, else the first that ran."""
    ran = [s for s in slots if s is not None and key(s) is not None]
    mine = slots[chosen]
    if top is not None:
        if mine is not None and key(mine) == top:
            return mine
        return next(s for s in ran if key(s) == top)
    if mine is not None and key(mine) is not None:
        return mine
    return ran[0] if ran else None


def cells(
    runs: Sequence[Run],
    chosen: Mapping[str, int],
    waits: Mapping[str, list[str]] | None = None,
) -> list[Cell]:
    """Every cell with its votes. A majority cell shows the majority's outputs, with
    every run outside it (the chosen one too) in ``dissent``; a cell the runs disagree
    on shows its system's ``chosen`` run's (``pick.picked``; run 0 for a system with
    none). ``waits`` gives each system's proposed objects the chosen run's to-be
    reads."""
    out: list[Cell] = []
    for (scenario, system), slots in by_cell(runs).items():
        top, votes, ran = _votes(slots)
        shown = _shown(slots, top, chosen.get(system, 0))
        mark = key(shown) if shown is not None else None
        out.append(
            Cell(
                scenario=scenario,
                system=system,
                agreement=agreement(votes),
                votes=votes,
                ran=ran,
                as_is=shown.as_is.outputs if shown else None,
                to_be=shown.to_be.outputs if shown else None,
                trace=Traces(
                    as_is=shown.as_is.trace if shown else None,
                    to_be=shown.to_be.trace if shown else None,
                ),
                dissent=[
                    Dissent(run=i, as_is=s.as_is.outputs, to_be=s.to_be.outputs)
                    for i, s in enumerate(slots)
                    if s is not None and (k := key(s)) is not None and k != mark
                ],
                waits_for=list((waits or {}).get(system, [])),
            )
        )
    return out


def moved(base: Sequence[Outputs], alt: Sequence[Outputs]) -> int:
    """The runs whose to-be the alternative changed (each run against itself)."""
    return sum(
        any(_norm(b.get(k)) != _norm(v) for k, v in a.items())
        for b, a in zip(base, alt, strict=True)
    )


def changes(base: Sequence[Outputs], alt: Sequence[Outputs]) -> bool:
    """Check 5 for one system: the alternative changes the to-be in most runs that ran
    both calls. ``base[i]`` and ``alt[i]`` are one run's outputs, as framed and under
    the alternative: each run is compared with itself, so a run that reads the request
    differently doesn't hide a claim the others hold."""
    return moved(base, alt) * 2 > len(base)


def structure(
    reads: Sequence[set[str]], kinds: Mapping[str, str]
) -> tuple[str | None, str | None]:
    """Whether the runs' to-be read the same proposed objects (§3b): ``agreed`` or
    ``disagree`` with which objects differed and which runs read them; null when no
    run reads any."""
    if not reads or not any(reads):
        return None, None
    if all(r == reads[0] for r in reads):
        return "agreed", None
    every = set[str]().union(*reads)
    split = sorted(every - every.intersection(*reads))
    parts = [
        f"{kinds.get(o, 'object')} {o}: read by run "
        + ", ".join(str(i + 1) for i, r in enumerate(reads) if o in r)
        for o in split
    ]
    return "disagree", "; ".join(parts)
