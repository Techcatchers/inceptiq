"""Act 6's pure half (ADR 0012 §6): a newer indexed commit or revision is found per
system against the one last read (a re-derivation's, else the simulation's); one
system's cells are replaced, every other's untouched, and Run checks keeps them; a
proposed line item that now exists and matches is no longer proposed (so the as-is
reads it and the cell runs), and one that differs fails its waiting cell with a diff.
No database."""

import uuid
from datetime import UTC, datetime

from core.agents.protolab import cells
from core.agents.protolab.accept import reads
from core.agents.protolab.inputs import Piece
from core.agents.protolab.schemas import (
    Frame,
    RecordField,
    SourceSlice,
    SystemRef,
)
from core.agents.protolab.structure import (
    Proposed,
    ProposedLineItem,
    ProposedPlanning,
)
from core.cr import conformance, rederive_checks
from core.cr.contract_schemas import Behaviour, Outcome, Rederivation, StoredConformance
from core.cr.tests.simulation_factory import frame, simulation_row
from core.db.rows import PlanItemRow, RepoSync

CODE = SystemRef(id="code:acme/erp", label="acme/erp", kind="code", commit="a" * 40)
PLAN = SystemRef(id="plan:ws/comp", label="Comp", kind="planning", commit="rev-1")
EXPECTED = Behaviour(
    statement="Pay 8%",
    outcomes=[
        Outcome(scenario="S1", outputs={"commission_cents": 1_800_000}),
        Outcome(scenario="S2", outputs={"commission_cents": 0}),
    ],
)
ITEM = ProposedLineItem(
    module="Commission",
    name="Clawback",
    format="boolean",
    dimensions=["Deals"],
    why="Flags a credit after payout",
    decisions=["D3"],
)


def _sync(ref: str, sha: str | None, status: str = "ok") -> RepoSync:
    return RepoSync(
        connection_id=uuid.uuid4(),
        plugin_id="toy",
        enabled=True,
        health="ok",
        ref=ref,
        status=status,
        sha=sha,
        error=None,
        finished_at=None,
    )


def _entry(system: str, commit: str) -> Rederivation:
    return Rederivation(
        system=system, commit=commit, code_hashes=[], at=datetime.now(UTC)
    )


def test_a_newer_commit_or_revision_is_found_per_system() -> None:
    read = rederive_checks.last_read([CODE, PLAN], None)
    assert read == {CODE.id: "a" * 40, PLAN.id: "rev-1"}
    syncs = [_sync("acme/erp", "b" * 40), _sync("ws/comp", "rev-1")]
    assert rederive_checks.newer(read, syncs) == {CODE.id: "b" * 40}
    busy = [_sync("acme/erp", "b" * 40, "running"), _sync("ws/comp", "rev-2")]
    assert rederive_checks.newer(read, busy) == {PLAN.id: "rev-2"}
    assert rederive_checks.newer(read, [_sync("acme/erp", None)]) == {}
    off = [_sync("acme/erp", "b" * 40).model_copy(update={"enabled": False})]
    assert rederive_checks.newer(read, off) == {}  # the job could never sync it
    lapsed = [
        _sync("acme/erp", "b" * 40).model_copy(update={"health": "needs_reconnect"})
    ]
    assert rederive_checks.newer(read, lapsed) == {}
    done = StoredConformance(cells=[], rederived=[_entry(CODE.id, "b" * 40)])
    again = rederive_checks.last_read([CODE, PLAN], done)
    assert rederive_checks.newer(again, syncs) == {}  # once per commit
    reverted = StoredConformance(
        cells=[], rederived=[_entry(CODE.id, "b" * 40), _entry(CODE.id, "a" * 40)]
    )  # A, then B, then A again: the last one is what was read
    assert rederive_checks.last(reverted, CODE.id) == "a" * 40
    assert rederive_checks.last(reverted, PLAN.id) is None
    back = [_sync("acme/erp", "b" * 40)]
    assert rederive_checks.newer(rederive_checks.last_read([CODE], reverted), back) == {
        CODE.id: "b" * 40
    }


def _checked() -> StoredConformance:
    p = conformance.pinned(simulation_row())
    assert not isinstance(p, str)
    return conformance.cells(EXPECTED, p)


def test_one_systems_cells_are_replaced_and_run_checks_keeps_them() -> None:
    stored = _checked()
    green = [
        c.model_copy(update={"status": "pass", "as_is": c.to_be})
        for c in stored.cells
        if c.system == "code"
    ]
    cells = rederive_checks.replaced(stored, "code", green)
    assert [(c.scenario, c.system) for c in cells] == [
        (c.scenario, c.system) for c in stored.cells
    ]
    assert {c.status for c in cells if c.system == "code"} == {"pass"}
    assert [c for c in cells if c.system == "plan"] == [
        c for c in stored.cells if c.system == "plan"
    ]
    held = StoredConformance(cells=cells, rederived=[_entry("code", "b" * 7)])
    kept = rederive_checks.overlay(_checked(), held)  # Run checks again, from data
    assert kept.cells == cells
    assert kept.rederived == held.rederived
    assert rederive_checks.overlay(stored, None) == stored
    assert rederive_checks.counts(held, "code")["pass"] == len(green)


def _proposed_frame() -> Frame:
    base = frame()
    fields = [
        *base.record_schema.fields,
        RecordField(name="clawback", type="bool", proposed=ITEM.id),
    ]
    return base.model_copy(
        update={
            "record_schema": base.record_schema.model_copy(update={"fields": fields}),
            "proposed": Proposed(planning=ProposedPlanning(line_items=[ITEM])),
        }
    )


def _item(fmt: str, dims: list[str]) -> PlanItemRow:
    return PlanItemRow(
        node_id=1,
        ref="ws/comp:Commission#Clawback",
        object="ws/comp",
        module="Commission",
        name="Clawback",
        format=fmt,
        applies_to=dims,
        formula=None,
        notes=None,
    )


TO_BE = "def run(record, params):\n    return record['clawback']\n"


def test_structure_that_now_exists_runs_the_cell_or_fails_it_with_a_diff() -> None:
    waiting = _proposed_frame()
    assert reads(TO_BE, waiting) == {ITEM.id}  # the cell waits for it today
    same, diffs = rederive_checks.settle_structure(
        waiting, [_item("BOOLEAN", ["Deals"])]
    )
    assert diffs == {}
    assert reads(TO_BE, same) == set()  # no longer proposed: the cell runs as usual
    assert same.proposed is not None
    assert same.proposed.planning is not None
    assert same.proposed.planning.line_items == []
    assert rederive_checks.settle_structure(waiting, [])[1] == {}  # still missing
    wrong, diffs = rederive_checks.settle_structure(
        waiting, [_item("NUMBER", ["Deals", "Time"])]
    )
    assert reads(TO_BE, wrong) == {ITEM.id}
    assert diffs == {
        ITEM.id: [
            "format boolean, found NUMBER",
            "dimensions Deals, found Deals, Time",
        ]
    }
    cell = (
        _checked()
        .cells[0]
        .model_copy(
            update={"status": "waits_structure", "waits_for": [ITEM.id, "Other.Item"]}
        )
    )
    (partly,) = rederive_checks.with_diffs([cell], diffs, wrong)
    assert (partly.status, partly.waits_for) == ("waits_structure", ["Other.Item"])
    whole = cell.model_copy(update={"waits_for": [ITEM.id]})
    (failed,) = rederive_checks.with_diffs([whole], diffs, wrong)
    assert (failed.status, failed.waits_for, failed.breaks) == ("fail", [], ["D3"])
    assert failed.diff == [f"{ITEM.id}: {d}" for d in diffs[ITEM.id]]


def test_no_run_returned_reads_not_run_with_the_reason() -> None:
    cells = rederive_checks.unrun(EXPECTED, frame(), CODE.id, "refused")
    assert {(c.status, c.reason) for c in cells} == {("not_run", "refused")}
    assert cells[0].to_be == {"commission_cents": 1_800_000}


def test_formats_compare_alike_both_ways() -> None:
    listed = ITEM.model_copy(update={"format": "list:Regions"})
    assert rederive_checks.line_item_diff(listed, _item("LIST", ["Deals"])) == []
    assert (
        rederive_checks.line_item_diff(
            ITEM.model_copy(update={"format": "list"}), _item("list:Regions", ["Deals"])
        )
        == []
    )
    assert rederive_checks.line_item_diff(
        listed, _item("list:Products", ["Deals"])
    ) == ["format list:Regions, found list:Products"]


def test_the_runs_vote_on_the_as_is_alone() -> None:
    p = conformance.pinned(simulation_row())
    assert not isinstance(p, str)
    expected = {o.scenario: o.outputs for o in EXPECTED.outcomes}
    voted = rederive_checks.as_is_votes(p.runs, expected)
    s3 = [c.to_be.outputs for r in p.runs for c in r.cells if c.scenario == "S3"]
    assert len({str(o) for o in s3}) > 1  # the runs' to-be differ on S3 ...
    found = cells.cells(voted, {})  # run 0 for every system
    assert {c.agreement for c in found} == {"agreed"}  # ... their as-is agree
    assert {c.scenario: c.to_be for c in found if c.system == "code"} == {
        "S1": {"commission_cents": 1_800_000},
        "S2": {"commission_cents": 0},
        "S3": {},
    }


def test_identical_symbols_need_no_model() -> None:
    sent = SourceSlice(ref="acme/erp:a.py#f", path="a.py", start_line=3, text="x\ny")
    old = CODE.model_copy(update={"sources": [sent]})
    same = Piece(ref=sent.ref, path="a.py", start_line=3, lines=("x", "y"))
    assert rederive_checks.identical(old, [same])
    moved = Piece(ref=sent.ref, path="a.py", start_line=4, lines=("x", "y"))
    assert not rederive_checks.identical(old, [moved])
    assert not rederive_checks.identical(CODE, [])
