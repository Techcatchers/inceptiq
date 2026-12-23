"""PACTIQ's build, pure (ADR 0012 §3b, §4, §9): outcomes from the cells Simulate showed
(the majority's, even when the canonical run dissents), a scenario the runs disagree on
left out with why, change targets from code's verdict (drafted or not) with assertions
whose every figure is a run figure, the systems touched with their roles, proposed
structure drafted and pinned, figures in rendered text refused, the decisions captured,
and the signers following the one risk the contract is scored at. No database."""

import json

from core.agents.protolab.figures import Sources, check_figures
from core.agents.protolab.schemas import Dissent, Draft, Execution, Matrix, Run
from core.agents.protolab.structure import (
    Proposed,
    ProposedColumn,
    ProposedDatabase,
    ProposedLineItem,
    ProposedPlanning,
)
from core.cr import contract_build as build
from core.cr import contract_drafts as drafts
from core.cr import signoff
from core.cr.conformance import Pinned, pinned
from core.cr.contract_schemas import (
    Behaviour,
    ContractDraft,
    DecisionCapture,
    TouchedSystem,
)
from core.cr.tests import fixture
from core.cr.tests.simulation_factory import CITE, frame, matrix, runs, simulation_row
from core.db.cr_rows import SimulationRow

ITEM = ProposedLineItem(
    module="Commission", name="clawback", format="boolean", why="Credits after payout"
)
COLUMN = ProposedColumn(table="credit", name="posted_after", type="boolean", why="x")
CENTS = "commission_cents"


def _pinned(row: SimulationRow) -> Pinned:
    found = pinned(row)
    assert not isinstance(found, str)
    return found


def _rows(found: list[Run]) -> list[object]:
    return [r.model_dump(mode="json") for r in found]


def _with_structure(item: ProposedLineItem = ITEM) -> SimulationRow:
    """The plan's canonical to-be reads a proposed line item, the code's a column."""
    proposed = frame().model_copy(
        update={
            "proposed": Proposed(
                planning=ProposedPlanning(line_items=[item]),
                database=ProposedDatabase(columns=[COLUMN]),
            )
        }
    )
    waits = {"plan": [item.id], "code": [COLUMN.id]}
    cells = [
        c.model_copy(update={"waits_for": waits[c.system]}) for c in matrix().cells
    ]
    return simulation_row(
        guessed=[],
        frame=json.loads(proposed.model_dump_json()),
        cells=Matrix(systems=matrix().systems, cells=cells).model_dump(mode="json"),
    )


def _consumer_plan() -> SimulationRow:
    """The plan needs no change: a consumer."""
    out: list[Run] = []
    for run in runs():
        logic = [
            rl.model_copy(
                update={
                    "logic": rl.logic.model_copy(
                        update={
                            "change": rl.logic.change.model_copy(
                                update={"needed": False}
                            )
                        }
                    )
                }
            )
            if rl.logic.system == "plan"
            else rl
            for rl in run.logic
        ]
        out.append(run.model_copy(update={"logic": logic}))
    return simulation_row(guessed=[], runs=_rows(out))


def test_outcomes_come_from_the_shown_cells_and_a_split_is_left_out() -> None:
    kept, left = build.outcomes(_pinned(simulation_row()))
    assert [(o.scenario, o.outputs) for o in kept] == [
        ("S1", {CENTS: 1_800_000}),
        ("S2", {CENTS: 0}),
    ]
    assert [(e.scenario, e.reason) for e in left] == [
        ("S3", "The runs disagree on Commission code")
    ]


def test_a_canonical_run_dissenting_on_a_majority_cell_doesnt_set_the_figure() -> None:
    """Runs 1 and 2 agree on S1's code; the canonical run 0 says otherwise."""
    out: list[Run] = []
    for i, run in enumerate(runs()):
        cells = [
            c.model_copy(update={"to_be": Execution(outputs={CENTS: 1_700_000})})
            if i == 0 and (c.scenario, c.system) == ("S1", "code")
            else c
            for c in run.cells
        ]
        out.append(run.model_copy(update={"cells": cells}))
    shown = [
        c.model_copy(
            update={
                "agreement": "majority",
                "votes": 2,
                "dissent": [Dissent(run=0, as_is=c.as_is, to_be={CENTS: 1_700_000})],
            }
        )
        if (c.scenario, c.system) == ("S1", "code")
        else c
        for c in matrix().cells
    ]
    row = simulation_row(
        guessed=[],
        runs=_rows(out),
        cells=Matrix(systems=matrix().systems, cells=shown).model_dump(mode="json"),
    )
    built = build.assemble(row, fixture.bundle(), [])
    assert (built.problems, built.new is not None) == ([], True)
    assert built.new is not None
    behaviour = Behaviour.model_validate(built.new.behaviour)
    assert behaviour.outcomes[0].outputs == {CENTS: 1_800_000}
    code = TouchedSystem.model_validate(built.new.systems[0])
    assert code.assertions[0].expected == {CENTS: 1_800_000}


def test_a_change_target_without_a_draft_still_gets_its_assertions() -> None:
    p = _pinned(simulation_row())
    kept, _ = build.outcomes(p)
    assert drafts.drafts(p, kept) == []  # production: check 6 waits for drafts
    touched = drafts.systems(p, [], kept)
    assert [(s.id, s.roles, s.change_kinds, s.assertion_count) for s in touched] == [
        ("code", ["change_target"], [], 2),
        ("plan", ["change_target"], [], 2),
    ]
    assert [s.source for s in touched] == ["code@a1b2c3d", "formulas@rev-118"]
    code = touched[0].assertions
    assert [(a.scenario, a.record_id, a.expected) for a in code] == [
        ("S1", "DL-4471", {CENTS: 1_800_000}),
        ("S2", "DL-4502", {CENTS: 0}),
    ]
    assert code[0].inputs["amount_cents"] == 22_500_000
    assert code[0].text.endswith('["commission_cents"] == 1800000')
    assert touched[1].assertions[0].text == "commission_cents for DL-4471 = 1800000"


def test_a_consumer_is_checked_never_a_target() -> None:
    built = build.assemble(_consumer_plan(), fixture.bundle(), [])
    assert built.new is not None
    touched = [TouchedSystem.model_validate(s) for s in built.new.systems]
    assert [(s.id, s.roles) for s in touched] == [
        ("code", ["change_target"]),
        ("plan", ["consumer"]),
    ]


def test_drafts_carry_assertions_and_a_forged_figure_is_refused() -> None:
    p = _pinned(simulation_row(runs=_rows(runs(drafted=True))))
    kept, _ = build.outcomes(p)
    found = drafts.drafts(p, kept)
    assert [(d.system, d.kind) for d in found] == [
        ("code", "code"),
        ("plan", "planning_formula"),
    ]
    assert drafts.systems(p, found, kept)[0].change_kinds == ["code"]
    code = found[0]
    assert drafts.assertion_problems(code.assertions, "code", p) == []
    forged = code.assertions[0].model_copy(update={"expected": {CENTS: 1}})
    assert drafts.assertion_problems([forged], "code", p) == [
        "code S1: an expected figure isn't a run output"
    ]


def test_a_patchs_hunk_header_is_no_figure() -> None:
    """CR-1081: check 6 passed the patch; read again as prose, ``-80,5`` and ``+80,9``
    were refused as -80.5 and 80.9, and the contract wasn't built."""
    patched = Draft(
        kind="code", target_ref=CITE, text="@@ -80,5 +80,9 @@\n- gross\n+ net"
    )
    out: list[Run] = []
    for run in runs(drafted=True):
        logic = [
            rl.model_copy(
                update={"logic": rl.logic.model_copy(update={"draft": patched})}
            )
            if rl.logic.system == "code"
            else rl
            for rl in run.logic
        ]
        out.append(run.model_copy(update={"logic": logic}))
    built = build.assemble(
        simulation_row(guessed=[], runs=_rows(out)), fixture.bundle(), []
    )
    assert built.problems == []
    assert built.new is not None
    kept = ContractDraft.model_validate(built.new.drafts[0])
    assert kept.changes.startswith("@@ -80,5 +80,9 @@")


def test_proposed_structure_is_drafted_and_pinned() -> None:
    p = _pinned(_with_structure())
    kept, _ = build.outcomes(p)
    found = {(d.system, d.kind): d for d in drafts.drafts(p, kept)}
    model = found[("plan", "planning_model")]
    assert "New line item Commission / clawback (boolean)" in model.changes
    assert len(model.assertions) == 2
    schema = found[(drafts.DATABASE, "db_schema")]
    assert (schema.changes, schema.assertions) == (drafts.DB_SCHEMA_PENDING, [])
    touched = {s.id: s for s in drafts.systems(p, list(found.values()), kept)}
    assert touched["plan"].roles == ["change_target", "new_structure"]
    assert [(t.ref, t.kind) for t in touched["plan"].touched] == [
        ("Commission.clawback", "proposed")
    ]
    assert [(t.ref, t.kind) for t in touched[drafts.DATABASE].touched] == [
        ("credit.posted_after", "proposed")
    ]
    pins = drafts.pins(p)
    assert [(x.system, len(x.sha256)) for x in pins] == [("code", 64), ("plan", 64)]
    assert drafts.pins(p) == pins  # the hash is stable
    built = build.assemble(_with_structure(), fixture.bundle(), [])
    assert built.problems == []  # code's rendered text states no figure


def test_a_figure_in_a_proposed_name_is_refused() -> None:
    sneaky = ITEM.model_copy(update={"name": "clawback over 7500"})
    framed = frame().model_copy(
        update={"proposed": Proposed(planning=ProposedPlanning(line_items=[sneaky]))}
    )
    sources = Sources(request=fixture.CR.text)
    assert any("name: 7500" in p for p in check_figures(framed, sources))  # check 8
    built = build.assemble(_with_structure(sneaky), fixture.bundle(), [])
    assert built.new is None  # the backstop on the rendered planning-model change
    assert [p for p in built.problems if "7500" not in p] == []
    assert any("planning_model changes: 7500" in p for p in built.problems)


def test_decisions_are_captured_with_their_sources_and_scenarios() -> None:
    found = build.capture(
        fixture.bundle(), [("S1", ["policy_by"]), ("S2", ["D3"])], {"policy_by": "D1"}
    )
    by = {d.label: d for d in found}
    assert set(by) == {"D1", "D3"}
    assert (by["D1"].reused_from, by["D1"].exercised_by) == (None, ["S1"])
    assert by["D1"].sources == [str(fixture.ANSWERS["Q-1042-01"][0].id)]
    assert (by["D1"].decided_by, by["D1"].question) == (
        fixture.LENA.id,
        "About comp.policy.by?",
    )
    assert (by["D3"].reused_from, by["D3"].sources, by["D3"].exercised_by) == (
        "CR-0991",
        [],
        ["S2"],
    )


def test_the_contracts_systems_raise_the_level_and_bring_their_signer() -> None:
    quiet = fixture.bundle(
        cr=fixture.CR.model_copy(update={"facts": {}, "change_type": "config_value"}),
        questions=[],
        decisions={},
        risk=None,
    )
    one = build.contract_risk(quiet, 1)
    seven = build.contract_risk(quiet, 7)
    assert (one.level, seven.level) == ("Very Low", "Low")
    # ADR 0014 §4: the level alone brings no signer (LEVEL_APPROVERS are gone)
    assert signoff.signer_set(quiet, one) == signoff.signer_set(quiet, seven)
    assert signoff.signer_set(quiet, seven).approved_alone


def test_a_full_assembly_and_what_refuses_one() -> None:
    bundle = fixture.bundle()
    built = build.assemble(simulation_row(guessed=[]), bundle, [])
    assert (built.problems, built.new is not None) == ([], True)
    assert built.new is not None
    risk = build.contract_risk(bundle, 2)
    assert built.risk == risk  # approval freezes the signers at this assessment
    assert built.new.signer_departments == []  # never the build's: approval's
    behaviour = Behaviour.model_validate(built.new.behaviour)
    assert [e.scenario for e in behaviour.excluded] == ["S3"]
    assert built.new.code_hash == runs()[0].code_hash
    assert {DecisionCapture.model_validate(d).label for d in built.new.decisions} == {
        "D1",
        "D3",
    }
    running = build.assemble(simulation_row(outcome=None, canonical=None), bundle, [])
    assert running == build.Built(None, None, ["SIM-0001 has no canonical run to pin"])
