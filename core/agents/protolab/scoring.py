"""The evaluator's two orders, in run terms (ADR 0012 §12.6), by code: each section's
scores per run, their mean, whether the pick flipped with the order, and the section
pick; the overall totals. Pure: a ``StoredEvaluation`` in, nothing called.

``orders[0]`` shows Run 1 as ``a`` and ``orders[1]`` Run 2 as ``a``, so in order ``o``
run ``o`` is side ``a``. Runs are indexed 0 and 1 here; the API names them 1 and 2.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from core.agents.protolab.eval_schemas import (
    MAX_SCORE,
    Coverage,
    Evaluation,
    Section,
    SectionPick,
    SectionScore,
    SideScore,
    StoredEvaluation,
    pick_for,
)

type State = Literal["ok", "one_order", "failed"]
MAX_COVERAGE_REASONS = 2
type RunPick = Literal["1", "2", "both", "tie"]
_IN_RUNS: dict[SectionPick, RunPick] = {
    "a": "1",
    "b": "2",
    "both": "both",
    "tie": "tie",
}


@dataclass(frozen=True)
class RunSide:
    """One run's side of a section across the orders that came back."""

    scores: list[int]
    reasons: list[str]
    """De-duplicated across the orders, order 1's first."""
    scenarios: list[str]

    @property
    def mean(self) -> float:
        return sum(self.scores) / len(self.scores)


@dataclass(frozen=True)
class Scored:
    section: Section
    runs: tuple[RunSide, RunSide]
    order_flip: bool
    """Run 1 higher in one order and Run 2 in the other: counted as ``tie``."""
    pick: RunPick


@dataclass(frozen=True)
class Totals:
    total: tuple[float, float]
    max: float
    pick: RunPick
    reasons: list[str]


def orders(ev: StoredEvaluation | None) -> list[tuple[int, Evaluation]]:
    """The orders that validated, with their index."""
    return [(i, e) for i, e in enumerate(ev.orders) if e is not None] if ev else []


def state(ev: StoredEvaluation) -> State:
    """``ok`` (both orders), ``one_order`` or ``failed``."""
    return ("failed", "one_order", "ok")[len(orders(ev))]


def _side(section: SectionScore, order: int, run: int) -> SideScore:
    return section.a if order == run else section.b


def _flip(winners: Sequence[int | None]) -> bool:
    """Each order's winning run (None on equal scores): flipped when both name one and
    they differ."""
    named = [w for w in winners if w is not None]
    return len(named) == 2 and named[0] != named[1]


def _winner(a: float, b: float) -> int | None:
    return None if a == b else (0 if a > b else 1)


def _unique(lists: Sequence[Sequence[str]]) -> list[str]:
    return list(dict.fromkeys(x for xs in lists for x in xs))


def _scored(name: Section, found: Sequence[tuple[int, SectionScore]]) -> Scored:
    runs = tuple(
        RunSide(
            scores=[_side(s, o, r).score for o, s in found],
            reasons=_unique([_side(s, o, r).reasons for o, s in found]),
            scenarios=_unique([_side(s, o, r).scenarios for o, s in found]),
        )
        for r in (0, 1)
    )
    one, two = runs
    flip = _flip(
        [_winner(_side(s, o, 0).score, _side(s, o, 1).score) for o, s in found]
    )
    pick: RunPick = "tie" if flip else _IN_RUNS[pick_for(one.mean, two.mean)]
    return Scored(section=name, runs=(one, two), order_flip=flip, pick=pick)


def systems(ev: StoredEvaluation | None) -> dict[str, list[Scored]]:
    """Each system's sections, in the first valid order's order."""
    valid = orders(ev)
    if not valid:
        return {}
    out: dict[str, list[Scored]] = {}
    for system in valid[0][1].systems:
        names: list[Section] = [s.section for s in system.sections]
        out[system.system] = [
            _scored(
                name,
                [
                    (o, s)
                    for o, e in valid
                    for sy in e.systems
                    if sy.system == system.system
                    for s in sy.sections
                    if s.section == name
                ],
            )
            for name in names
        ]
    return out


def totals(ev: StoredEvaluation | None) -> Totals | None:
    """The summed means over every scored section, per run, and §12.6's rule over
    them; ``tie`` when the evaluator's overall pick flipped with the order."""
    valid = orders(ev)
    scored = [s for found in systems(ev).values() for s in found]
    if not valid or not scored:
        return None
    one, two = (sum(s.runs[r].mean for s in scored) for r in (0, 1))
    winners = [
        None
        if e.overall.pick in ("both", "tie")
        else (o if e.overall.pick == "a" else 1 - o)
        for o, e in valid
    ]
    pick: RunPick = (
        "tie" if _flip(winners) else _IN_RUNS[pick_for(one, two, len(scored))]
    )
    return Totals(
        total=(one, two),
        max=float(MAX_SCORE * len(scored)),
        pick=pick,
        reasons=_unique([e.overall.reasons for _, e in valid]),
    )


def means(ev: StoredEvaluation | None) -> dict[str, list[dict[str, float]]]:
    """Each system's section means per run index, for ``pick.choose``. A section whose
    pick flipped with the order counts as ``tie`` (§12.6): both runs take its overall
    mean, so it moves no margin. Empty with no valid order."""
    out: dict[str, list[dict[str, float]]] = {}
    for system, found in systems(ev).items():
        one: dict[str, float] = {}
        two: dict[str, float] = {}
        for s in found:
            m = (s.runs[0].mean, s.runs[1].mean)
            if s.order_flip:
                m = ((m[0] + m[1]) / 2,) * 2
            one[s.section], two[s.section] = m
        out[system] = [one, two]
    return out


def flips(ev: StoredEvaluation | None) -> list[Scored]:
    """The sections whose pick flipped with the order (both orders came back)."""
    return [s for found in systems(ev).values() for s in found if s.order_flip]


def coverage(ev: StoredEvaluation | None) -> list[Coverage]:
    """Coverage across the orders that came back, by scenario (IDs mean the same run
    in both orders, unlike ``a`` and ``b``): a ``duplicate`` only when every one of
    them calls it a duplicate of the same scenario, else ``keep``; the reasons of the
    orders that agree with the verdict, at most two."""
    valid = [e for _, e in orders(ev)]
    if not valid:
        return []
    by = [{c.scenario: c for c in e.coverage} for e in valid]
    out: list[Coverage] = []
    for c in valid[0].coverage:
        seen = [b[c.scenario] for b in by if c.scenario in b]
        dup = len(seen) == len(by) and all(
            x.verdict == "duplicate" and x.of == c.of for x in seen
        )
        agree = [x.reasons for x in seen if (x.verdict == "duplicate") == dup]
        out.append(
            Coverage(
                scenario=c.scenario,
                verdict="duplicate" if dup else "keep",
                of=c.of if dup else None,
                reasons=_unique(agree)[:MAX_COVERAGE_REASONS],
            )
        )
    return out
