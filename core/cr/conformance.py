"""Conformance (ADR 0012 §6), pure: each scenario-by-system cell compares that system's
as-is, as Simulate showed it (the picked run's; k = 3: the majority's, else the
canonical run's), with the
contract's expected outputs. Owners
and consumers are checked alike: a consumer passes when today's logic already gives the
expected result. No model and no sandbox; nothing is called.

It reads row types only, never the loop, the contract module, the views or a
repository (an import-linter contract), so the CR loop's close can call it.
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Literal

from pydantic import TypeAdapter

from core.agents.protolab import pick
from core.agents.protolab.cells import CLOSE_CALL, split
from core.agents.protolab.checks import same
from core.agents.protolab.schemas import (
    Cell,
    Frame,
    FromDecision,
    Logic,
    Matrix,
    Outputs,
    Run,
    StoredRecord,
    code_hash,
)
from core.cr.contract_schemas import (
    Behaviour,
    ConformanceCell,
    ConformanceCount,
    StoredConformance,
)
from core.db.cr_rows import SimulationRow

_RUNS = TypeAdapter(list[Run])
_RECORDS = TypeAdapter(list[StoredRecord])
_LABEL = re.compile(r"^D\d+$")
type NotRun = Literal["disagree", "close_call", "failed", "left_out"]


@dataclass(frozen=True)
class Pinned:
    """What a contract pins of an ``ok`` simulation: its frame, its cells, every run
    and each system's picked run (``pick.picked``: k = 3 rows' canonical run for every
    system). Figures are the cells' shown outputs (what Simulate showed and the owner
    approved); the picked runs give the logic and the code hash."""

    frame: Frame
    matrix: Matrix
    runs: list[Run]
    picks: Mapping[str, int]
    records: Mapping[str, StoredRecord]

    def shown(self, scenario: str, system: str) -> Cell | None:
        return next(
            (
                c
                for c in self.matrix.cells
                if c.scenario == scenario and c.system == system
            ),
            None,
        )

    def ran(self, scenario: str, system: str) -> list[Outputs]:
        """Every run's to-be outputs for the cell, refused logic and failed calls
        aside: what an expected figure must be one of (rule 3)."""
        return [
            c.to_be.outputs
            for r in self.runs
            for c in r.cells
            if (c.scenario, c.system) == (scenario, system)
            and not c.refused
            and c.to_be.outputs is not None
        ]

    def run_of(self, system: str) -> Run | None:
        """The run ``system``'s figures and logic come from; None with no pick."""
        index = self.picks.get(system)
        return None if index is None else self.runs[index]

    def logic(self, system: str) -> Logic | None:
        run = self.run_of(system)
        if run is None:
            return None
        return next((rl.logic for rl in run.logic if rl.logic.system == system), None)

    def code_hash(self) -> str:
        """sha256 over each system's picked as-is and to-be (§12.7), as
        ``code_hash({system: {as_is, to_be}})``: a k = 3 row's canonical
        ``Run.code_hash``."""
        code = {
            system: {"as_is": logic.as_is.code, "to_be": logic.to_be.code}
            for system in self.picks
            if (logic := self.logic(system)) is not None
        }
        return code_hash(code)


def pinned(simulation: SimulationRow) -> Pinned | str:
    """The simulation's picked parts, or why it has none to pin."""
    picks = pick.picked(simulation)
    if (
        simulation.outcome != "ok"
        or simulation.frame is None
        or simulation.cells is None
        or not picks
    ):
        return f"{simulation.id} has no canonical run to pin"
    runs = _RUNS.validate_python(simulation.runs)
    if not all(0 <= run < len(runs) for run in picks.values()):
        return f"{simulation.id}'s canonical run isn't stored"
    return Pinned(
        frame=Frame.model_validate(simulation.frame),
        matrix=Matrix.model_validate(simulation.cells),
        runs=runs,
        picks=picks,
        records={r.id: r for r in _RECORDS.validate_python(simulation.records)},
    )


def matches(expected: Outputs, actual: Outputs) -> bool:
    """Every expected output, compared as code compares figures (``same``)."""
    return all(k in actual and same(v, actual[k]) for k, v in expected.items())


def _breaks(p: Pinned, scenario: str, system: str) -> list[str]:
    """The decisions a failing cell's scenario exercises, directly or through a param
    they bind; else the decisions the system's change names."""
    binds = {
        param.name: param.source.decision
        for param in p.frame.params
        if isinstance(param.source, FromDecision)
    }
    claims = [c for s in p.frame.scenarios if s.id == scenario for c in s.exercises]
    found = [binds.get(c, c) for c in claims if c in binds or _LABEL.match(c)]
    if not found and (logic := p.logic(system)) is not None:
        found = list(logic.change.decisions)
    return sorted(set(found))


def cells(behaviour: Behaviour, p: Pinned) -> StoredConformance:
    """Every scenario by system the simulation ran. ``waits_structure`` when the
    canonical to-be reads a proposed object; ``not_run`` when the scenario has no
    expected outputs (left out), the runs disagree (k = 3) or are a close call nobody
    decided (§12.8), or no run's call returned."""
    expected = {o.scenario: o.outputs for o in behaviour.outcomes}
    out: list[ConformanceCell] = []
    for c in p.matrix.cells:
        want = expected.get(c.scenario)
        logic = p.logic(c.system)
        both = [*logic.as_is.cites, *logic.to_be.cites] if logic else []
        cites = list({(x.ref, tuple(x.lines)): x for x in reversed(both)}.values())[
            ::-1
        ]
        # A proposed object a newer read shows is act 6's: it runs the cell, or fails
        # it with the diff (rederive_checks.settle_structure, with_diffs).
        reason: NotRun | None = None
        if split(c):  # k = 3's ``disagree``, or two runs' close call nobody decided
            reason = "close_call" if c.agreement == CLOSE_CALL else "disagree"
        elif want is None:
            reason = "left_out"
        elif c.as_is is None:
            reason = "failed"
        if c.waits_for:
            status, reason = "waits_structure", None
        elif reason is not None or want is None or c.as_is is None:
            status = "not_run"
        else:
            status = "pass" if matches(want, c.as_is) else "fail"
        out.append(
            ConformanceCell(
                scenario=c.scenario,
                system=c.system,
                status=status,
                reason=reason,
                waits_for=list(c.waits_for),
                breaks=_breaks(p, c.scenario, c.system) if status == "fail" else [],
                as_is=c.as_is,
                to_be=want,
                cites=cites,
                traces=c.trace,
            )
        )
    return StoredConformance(cells=out)


def replaced(
    conformance: StoredConformance, systems: Collection[str]
) -> StoredConformance:
    """``systems``' cells as ``not_run``, ``replaced``: a later contract holds their
    to-be now (ADR 0015 §6), so only the newest to-be per system is checked."""
    if not systems:
        return conformance
    gone: dict[str, object] = {
        "status": "not_run",
        "reason": "replaced",
        "breaks": list[str](),
        "diff": list[str](),
        "waits_for": list[str](),
    }
    return conformance.model_copy(
        update={
            "cells": [
                c.model_copy(update=gone) if c.system in systems else c
                for c in conformance.cells
            ]
        }
    )


def count(conformance: StoredConformance, system: str) -> ConformanceCount:
    """One system's cells by status; ``waits_structure`` counts as not run."""
    mine = [c.status for c in conformance.cells if c.system == system]
    return ConformanceCount.model_validate(
        {
            "pass": mine.count("pass"),
            "fail": mine.count("fail"),
            "not_run": len(mine) - mine.count("pass") - mine.count("fail"),
        }
    )
