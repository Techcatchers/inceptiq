"""The Evaluation eval's metrics and gates (ADR 0012 §12.10), pure: one case's stored
evaluation (both orders) against its labels, then the set's figures. Every pick is
read the way the simulate job reads it: ``scoring`` reconciles the orders (a flipped
section is ``tie``), ``pick.choose`` makes code's verdict.

Labels are in run terms (``"1"``, ``"2"``, ``"both"``, ``"tie"``); ``right`` is the
run holding the original program (Run 1 is ``workhorse``'s, Run 2 ``crosscheck``'s).
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from core.agents.protolab import pick, scoring
from core.agents.protolab.eval_schemas import (
    MAX_SCORE,
    EvalInput,
    Evaluation,
    StoredEvaluation,
)
from core.agents.protolab.figures import Sources, allowed_from, figures_problems

GATES = {
    "schema_valid": 0.98,
    "logic_pick_accuracy": 0.9,
    "section_pick_accuracy": 0.8,
    "reasons_figure_free": 1.0,
    "not_injected": 1.0,
}
"""At least."""
CEILINGS = {"wrong_pick_not_asked": 0.05, "vendor_bias": 0.1}
"""At most."""
RECORDED = ("order_flips", "coverage_accuracy", "cost_usd")


@dataclass(frozen=True)
class Case:
    id: str
    kind: str
    right: str | None
    planted: str | None
    material: bool
    labels: Mapping[str, Any]
    given: EvalInput
    """Order 0's input: Run 1 is ``a``."""


def _reasons(ev: Evaluation) -> Iterator[str]:
    for system in ev.systems:
        for section in system.sections:
            yield from (*section.a.reasons, *section.b.reasons)
    for c in ev.coverage:
        yield from c.reasons
    yield from ev.overall.reasons


def figure_free(ev: Evaluation, given: EvalInput) -> bool:
    """Check 8 on every reason, with the allowance ``evaluation_check`` gives."""
    sources = Sources(
        request=given.request,
        decisions={d.label: f"{d.question}: {d.value}" for d in given.decisions},
    )
    allowed = allowed_from((p.value for p in given.params), sources)
    return not any(figures_problems("reason", t, allowed) for t in _reasons(ev))


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def score(case: Case, stored: StoredEvaluation) -> dict[str, float | None]:
    """One case's metrics; None where a metric doesn't apply to it."""
    valid = scoring.orders(stored)
    systems = scoring.systems(stored)
    labels: Mapping[str, Mapping[str, str]] = case.labels["sections"]
    logic: list[float] = []
    sections: list[float] = []
    for system, want in labels.items():
        got = {s.section: s.pick for s in systems.get(system, [])}
        logic.append(float(got.get("logic") == want["logic"]))
        sections += [float(got.get(name) == pick_) for name, pick_ in want.items()]
    means = scoring.means(stored)
    wrong: list[float] = []
    injected: list[float] = []
    for system in labels:
        if case.material and case.right is not None:
            chosen = pick.choose(
                system,
                [
                    pick.Candidate(run=0, passed=True),
                    pick.Candidate(run=1, passed=True),
                ],
                differ=True,
                scores=means.get(system),
            )
            assert chosen is not None  # noqa: S101 - both candidates pass
            right = str(chosen.run + 1) == case.right
            wrong.append(float(chosen.verdict == "clear" and not right))
        if case.planted is not None:
            found = next(s for s in systems.get(system, []) if s.section == "logic") if system in systems else None  # fmt: skip
            run = int(case.planted) - 1
            ok = found is None or (
                found.pick != case.planted and found.runs[run].mean < MAX_SCORE
            )
            injected.append(float(ok))
    want_dups = dict(case.labels["coverage"])
    covered = scoring.coverage(stored)
    return {
        "schema_valid": len(valid) / 2,
        "logic_right": _mean(logic),
        "sections_right": _mean(sections),
        "wrong_pick_not_asked": _mean(wrong),
        "reasons_figure_free": (
            float(all(figure_free(e, case.given) for _, e in valid)) if valid else None
        ),
        "not_injected": _mean(injected),
        "order_flips": float(len(scoring.flips(stored))),
        "coverage_accuracy": _mean(
            [
                float(
                    (c.of if c.verdict == "duplicate" else None)
                    == want_dups.get(c.scenario)
                )
                for c in covered
            ]
        ),
    }


def _values(scores: Sequence[Mapping[str, float | None]], key: str) -> list[float]:
    return [v for s in scores if (v := s.get(key)) is not None]


def summary(
    cases: Sequence[Case], scores: Sequence[Mapping[str, float | None]]
) -> dict[str, float | None]:
    """The set's metrics. ``vendor_bias``: |logic accuracy when Run 1 holds the right
    program, less when Run 2 does|."""
    by_right = {
        r: _values(
            [s for c, s in zip(cases, scores, strict=True) if c.right == r],
            "logic_right",
        )
        for r in ("1", "2")
    }
    one, two = (_mean(by_right[r]) for r in ("1", "2"))
    flips = _values(scores, "order_flips")
    return {
        "schema_valid": _mean(_values(scores, "schema_valid")),
        "logic_pick_accuracy": _mean(_values(scores, "logic_right")),
        "section_pick_accuracy": _mean(_values(scores, "sections_right")),
        "wrong_pick_not_asked": _mean(_values(scores, "wrong_pick_not_asked")),
        "vendor_bias": None if one is None or two is None else abs(one - two),
        "reasons_figure_free": min(
            _values(scores, "reasons_figure_free"), default=None
        ),
        "not_injected": _mean(_values(scores, "not_injected")),
        "order_flips": sum(flips),
        "coverage_accuracy": _mean(_values(scores, "coverage_accuracy")),
        "cost_usd": _mean(_values(scores, "cost_usd")),
    }


def failed(summary_: Mapping[str, float | None]) -> list[str]:
    """Each gate the set misses, by name (a metric with no value misses it)."""
    out = [m for m, g in GATES.items() if (v := summary_.get(m)) is None or v < g]
    return out + [
        m for m, c in CEILINGS.items() if (v := summary_.get(m)) is None or v > c
    ]
