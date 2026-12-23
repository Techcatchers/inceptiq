"""Act 6's pure half (ADR 0012 §6): which systems read an older commit than the index
holds, the proposed structure that now exists, and one system's re-derived cells merged
into the contract's conformance. Row types in, values out: no repository, no queue, no
sandbox and no model, so Run checks and the re-derive job share it.
"""

from collections.abc import Mapping, Sequence

from core.agents.protolab.pieces import Piece
from core.agents.protolab.schemas import Frame, Logic, Outputs, Run, SystemRef, Traces
from core.agents.protolab.structure import ProposedLineItem
from core.cr.contract_schemas import Behaviour, ConformanceCell, StoredConformance
from core.db.rows import PlanItemRow, RepoSync

READS = ("code", "planning")
"""The system kinds whose commit or revision the index holds."""
SYNCED = ("ok", "unchanged")
STATUSES = ("pass", "fail", "not_run", "waits_structure")


def resource(system_id: str) -> str:
    """``code:<owner/name>`` or ``plan:<model>`` → the connection's resource ref."""
    return system_id.partition(":")[2]


def last_read(
    systems: Sequence[SystemRef], stored: StoredConformance | None
) -> dict[str, str]:
    """Each code or planning system's commit (or revision) as last read: its latest
    re-derivation's, else the pinned simulation's."""
    read = {s.id: s.commit for s in systems if s.kind in READS}
    for r in stored.rederived if stored else ():
        if r.system in read:
            read[r.system] = r.commit
    return read


def newer(read: Mapping[str, str], syncs: Sequence[RepoSync]) -> dict[str, str]:
    """The systems whose resource the index holds at another commit than ``read``,
    each with that commit. A resource never synced, failed or busy, or on a
    connection switched off or needing a reconnect, counts as unread (the job could
    never sync it).

    Note: any other commit counts as newer; the index only moves forward, since
    a sync takes the branch head (a revert reads as a newer commit, A then B then A)."""
    indexed = {
        r.ref: r.sha
        for r in syncs
        if r.status in SYNCED and r.sha and r.enabled and r.health != "needs_reconnect"
    }
    out: dict[str, str] = {}
    for system, commit in read.items():
        sha = indexed.get(resource(system))
        if sha and sha != commit:
            out[system] = sha
    return out


def last(stored: StoredConformance | None, system: str) -> str | None:
    """The commit ``system`` was last re-derived at, if ever: "done" for a job means
    this, so a revert to an earlier commit re-derives again."""
    found = [r.commit for r in stored.rederived if r.system == system] if stored else []
    return found[-1] if found else None


def identical(old: SystemRef, pieces: Sequence[Piece]) -> bool:
    """Whether the cited symbols or line items read now are byte for byte the ones the
    simulation sent: the re-derivation then needs no model."""
    sent = [(x.ref, x.start_line, x.text) for x in old.sources]
    now = [(p.ref, p.start_line, "\n".join(p.lines)) for p in pieces]
    return bool(sent) and sorted(sent) == sorted(now)


def as_is_votes(runs: Sequence[Run], expected: Mapping[str, Outputs]) -> list[Run]:
    """The runs as act 6 compares them: each cell's to-be set to the contract's
    expected outputs (``{}`` for a scenario left out), so the runs vote on the as-is
    alone; the re-derivation's to-be is never the contract's."""
    out: list[Run] = []
    for r in runs:
        cells = [
            c.model_copy(
                update={
                    "to_be": c.to_be.model_copy(
                        update={"outputs": dict(expected.get(c.scenario, {}))}
                    )
                }
            )
            for c in r.cells
        ]
        out.append(r.model_copy(update={"cells": cells}))
    return out


def counts(conformance: StoredConformance, system: str | None = None) -> dict[str, int]:
    """Cells by status, for the ``conformance_run`` event and the log: every
    system's, or ``system``'s."""
    found = [
        c.status for c in conformance.cells if system is None or c.system == system
    ]
    return {k: found.count(k) for k in STATUSES}


def replaced(
    stored: StoredConformance, system: str, cells: Sequence[ConformanceCell]
) -> list[ConformanceCell]:
    """``stored``'s cells with ``system``'s taken from ``cells`` by scenario, in place;
    every other system's untouched."""
    new = {c.scenario: c for c in cells if c.system == system}
    return [new.get(c.scenario, c) if c.system == system else c for c in stored.cells]


def overlay(
    fresh: StoredConformance, stored: StoredConformance | None
) -> StoredConformance:
    """Run checks from stored data: the cells of every system act 6 re-derived stay
    the re-derived ones, and their re-derivations stay listed."""
    if stored is None or not stored.rederived:
        return fresh
    mine = {r.system for r in stored.rederived}
    kept = {(c.scenario, c.system): c for c in stored.cells if c.system in mine}
    return StoredConformance(
        cells=[kept.get((c.scenario, c.system), c) for c in fresh.cells],
        rederived=stored.rederived,
    )


def with_pinned_to_be(runs: Sequence[Run], system: str, pinned: Logic) -> list[Run]:
    """The runs with ``system``'s to-be and change put back to the contract's
    canonical ones, so the cells cite the signed to-be and name its decisions; the
    as-is stays each run's own."""
    return [
        r.model_copy(
            update={
                "logic": [
                    rl.model_copy(
                        update={
                            "logic": rl.logic.model_copy(
                                update={"to_be": pinned.to_be, "change": pinned.change}
                            )
                        }
                    )
                    if rl.logic.system == system
                    else rl
                    for rl in r.logic
                ]
            }
        )
        for r in runs
    ]


def pinned_traces(
    found: Sequence[ConformanceCell], pinned: Mapping[str, Traces]
) -> list[ConformanceCell]:
    """Each re-derived cell with today's trace from its run and the to-be's from the
    pinned cell for its scenario (the to-be stays the contract's)."""
    return [
        c.model_copy(
            update={
                "traces": Traces(
                    as_is=c.traces.as_is,
                    to_be=pinned[c.scenario].to_be if c.scenario in pinned else None,
                )
            }
        )
        for c in found
    ]


def _norm(fmt: str) -> tuple[str, str | None]:
    """A format as its kind and its list, both sides alike: ``list:Products`` and
    ``LIST`` share the kind, and the lists compare only when both name one.
    Note: a planning tool's own format words, lower-cased."""
    kind, _, named = fmt.lower().partition(":")
    return kind, named or None


def line_item_diff(want: ProposedLineItem, have: PlanItemRow) -> list[str]:
    """How an existing line item differs from the proposed one: its format and its
    dimensions. Empty when it matches."""
    out: list[str] = []
    (a, x), (b, y) = _norm(want.format), _norm(have.format)
    if a != b or (x and y and x != y):
        out.append(f"format {want.format}, found {have.format}")
    if sorted(want.dimensions) != sorted(have.applies_to):
        dims = ", ".join(sorted(have.applies_to)) or "none"
        out.append(
            f"dimensions {', '.join(sorted(want.dimensions)) or 'none'}, found {dims}"
        )
    return out


def settle_structure(
    frame: Frame, existing: Sequence[PlanItemRow]
) -> tuple[Frame, dict[str, list[str]]]:
    """The proposed line items a newer read shows (§6): one that matches is no longer
    proposed, so as-is runs read it as a field and the cell runs as usual; one that
    differs is returned with its diff, and its cell fails on it. A proposed object
    still missing keeps the cell waiting. ``existing`` is the reader's model's line
    items for a planning system (``rederive_read``).

    Note: line items only; proposed columns wait for the database's table list
    (ADR 0013), which isn't read yet."""
    planning = frame.proposed.planning if frame.proposed else None
    if planning is None:
        return frame, {}
    have = {(i.module, i.name): i for i in existing}
    diffs: dict[str, list[str]] = {}
    matched: set[str] = set()
    for item in planning.line_items:
        found = have.get((item.module, item.name))
        if found is None:
            continue
        if diff := line_item_diff(item, found):
            diffs[item.id] = diff
        else:
            matched.add(item.id)
    if not matched or frame.proposed is None:
        return frame, diffs
    left = [i for i in planning.line_items if i.id not in matched]
    proposed = frame.proposed.model_copy(
        update={"planning": planning.model_copy(update={"line_items": left})}
    )
    fields = [
        f.model_copy(update={"proposed": None}) if f.proposed in matched else f
        for f in frame.record_schema.fields
    ]
    schema = frame.record_schema.model_copy(update={"fields": fields})
    return frame.model_copy(
        update={"proposed": proposed, "record_schema": schema}
    ), diffs


def with_diffs(
    cells: Sequence[ConformanceCell], diffs: Mapping[str, list[str]], frame: Frame
) -> list[ConformanceCell]:
    """A waiting cell whose proposed objects all exist now but differ fails with the
    diff and the decisions that need them; one with some still missing waits for
    those, the diff shown beside."""
    needs = frame.proposed.fields() if frame.proposed else {}
    out: list[ConformanceCell] = []
    for c in cells:
        found = [f"{o}: {d}" for o in c.waits_for if o in diffs for d in diffs[o]]
        if c.status != "waits_structure" or not found:
            out.append(c)
            continue
        missing = [o for o in c.waits_for if o not in diffs]
        failed = not missing
        breaks = sorted(
            {
                d
                for o in c.waits_for
                if o in diffs and o in needs
                for d in needs[o].decisions
            }
        )
        out.append(
            c.model_copy(
                update={
                    "status": "fail" if failed else "waits_structure",
                    "waits_for": missing,
                    "diff": found,
                    "breaks": breaks if failed else [],
                }
            )
        )
    return out


def unrun(
    behaviour: Behaviour, frame: Frame, system: str, reason: str
) -> list[ConformanceCell]:
    """Every scenario's cell ``not_run`` for ``system``: no re-derived run returned a
    cell (``refused`` logic), or the cited symbols are gone (``refs_gone``)."""
    expected = {o.scenario: o.outputs for o in behaviour.outcomes}
    return [
        ConformanceCell.model_validate(
            {
                "scenario": s.id,
                "system": system,
                "status": "not_run",
                "reason": reason,
                "breaks": [],
                "as_is": None,
                "to_be": expected.get(s.id),
                "cites": [],
                "traces": {},
            }
        )
        for s in frame.scenarios
    ]
