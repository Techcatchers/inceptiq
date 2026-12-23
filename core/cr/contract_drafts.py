"""The contract's drafts, assertions, proposed pins and systems touched (ADR 0012 §3b,
§9), built by code from the pinned simulation. Pure: no I/O and no model. Expected
figures are the cells' shown to-be outputs (what Simulate showed), and
``assertion_problems`` checks each is a run's output and each input a stored value.

A change target is a system whose canonical logic says a change is needed: code's
verdict on logic that passed the checks. A draft is optional until step 4's drafts by
kind; a change target gets its assertions either way.
"""

import hashlib
import json
from collections.abc import Sequence

from core.agents.protolab.schemas import Outputs, Scalar
from core.agents.protolab.structure import (
    ProposedColumn,
    ProposedLineItem,
    ProposedPlanning,
)
from core.cr.conformance import Pinned, matches
from core.cr.contract_schemas import (
    Assertion,
    ContractDraft,
    DraftKind,
    Outcome,
    ProposedPin,
    SystemRole,
    Touched,
    TouchedSystem,
)

DATABASE = "database"
"""The system a ``db_schema`` draft targets (rule 9: core says only "database")."""
DB_SCHEMA_PENDING = (
    "Rendered when the database plugin lands: the plugin renders the DDL and its "
    "check queries from the proposed structure, never a model."
)
"""Code's own text, so it states no figure: the rendered text is figure-checked."""
_SOURCE = {"code": "code", "planning": "formulas", "database": "schema"}
type Proposed = ProposedColumn | ProposedLineItem


def same_outputs(a: Outputs, b: Outputs) -> bool:
    return a.keys() == b.keys() and matches(a, b)


def _shown(value: Scalar) -> str:
    return json.dumps(value)


def _text(code: bool, record_id: str, expected: Outputs) -> str:
    """An assertion in the app's terms: a test line for code, a cell value for a plan."""
    if code:
        return "; ".join(
            f"assert run(records[{_shown(record_id)}], params)[{_shown(k)}] == "
            f"{_shown(v)}"
            for k, v in expected.items()
        )
    return "; ".join(f"{k} for {record_id} = {_shown(v)}" for k, v in expected.items())


def assertions(
    p: Pinned, system: str, kept: Sequence[Outcome], *, code: bool
) -> list[Assertion]:
    """One per scenario kept: its record's inputs (with the scenario's ``sets``) and
    the system's shown to-be."""
    out: list[Assertion] = []
    for o in kept:
        scenario = next(s for s in p.frame.scenarios if s.id == o.scenario)
        cell = p.shown(o.scenario, system)
        record = p.records.get(scenario.record_id)
        if cell is None or cell.to_be is None or record is None:
            continue
        expected = dict(cell.to_be)
        out.append(
            Assertion(
                scenario=o.scenario,
                record_id=scenario.record_id,
                inputs={**record.values, **scenario.sets},
                expected=expected,
                text=_text(code, scenario.record_id, expected),
            )
        )
    return out


def reads(p: Pinned, system: str) -> list[Proposed]:
    """The proposed columns and line items the system's canonical to-be reads."""
    fields = p.frame.proposed.fields() if p.frame.proposed else {}
    ids = {o for c in p.matrix.cells if c.system == system for o in c.waits_for}
    return [fields[i] for i in sorted(ids) if i in fields]


def _planning_changes(
    planning: ProposedPlanning, items: Sequence[ProposedLineItem]
) -> str:
    """The planning-model change as a readable list, rendered from the structure.

    Note: every proposed model, module, list and property is listed with the line
    items read; prune to what those line items need when a case shows the noise."""
    lines = [f"New model {m.name}: {m.why}" for m in planning.models]
    lines += [f"New module {m.model} / {m.name}: {m.why}" for m in planning.modules]
    lines += [f"New list {x.name}: {x.why}" for x in planning.lists]
    lines += [
        f"New list property {x.list} / {x.name} ({x.format}): {x.why}"
        for x in planning.properties
    ]
    for i in items:
        by = f", by {', '.join(i.dimensions)}" if i.dimensions else ""
        lines.append(f"New line item {i.module} / {i.name} ({i.format}{by}): {i.why}")
    lines += [f"Change {a.target}: {a.change}" for a in planning.alter]
    return "\n".join(lines)


def _planning_draft(
    system: str,
    planning: ProposedPlanning,
    items: Sequence[ProposedLineItem],
    found: list[Assertion],
) -> ContractDraft:
    return ContractDraft(
        system=system,
        kind="planning_model",
        target=", ".join(sorted({i.module for i in items})),
        changes=_planning_changes(planning, items),
        assertions=found,
        why="; ".join(dict.fromkeys(i.why for i in items)),
        decisions=sorted({d for i in items for d in i.decisions}),
    )


def _db_draft(columns: Sequence[ProposedColumn]) -> ContractDraft:
    unique = list({c.id: c for c in columns}.values())
    return ContractDraft(
        system=DATABASE,
        kind="db_schema",
        target=", ".join(sorted({c.table for c in unique})),
        # TODO(ADR 0013): Connection.render_schema(proposed) renders the DDL and its
        # check queries; a stub until the database plugin lands.
        changes=DB_SCHEMA_PENDING,
        assertions=[],
        why="; ".join(dict.fromkeys(c.why for c in unique)),
        decisions=sorted({d for c in unique for d in c.decisions}),
    )


def drafts(p: Pinned, kept: Sequence[Outcome]) -> list[ContractDraft]:
    """Drafts where the logic lives (§3b): a change target's own draft when its
    canonical run wrote one; a planning-model change for the proposed line items a
    system reads; one database-schema draft for the proposed columns any reads."""
    out: list[ContractDraft] = []
    columns: list[ProposedColumn] = []
    planning = p.frame.proposed.planning if p.frame.proposed else None
    for system in p.matrix.systems:
        logic = p.logic(system.id)
        if logic and logic.change.needed and logic.draft:
            kind: DraftKind = logic.draft.kind
            out.append(
                ContractDraft(
                    system=system.id,
                    kind=kind,
                    target=logic.draft.target_ref,
                    changes=logic.draft.text,
                    assertions=assertions(p, system.id, kept, code=kind == "code"),
                    why=logic.change.why,
                    decisions=list(logic.change.decisions),
                )
            )
        found = reads(p, system.id)
        columns += [o for o in found if isinstance(o, ProposedColumn)]
        items = [o for o in found if isinstance(o, ProposedLineItem)]
        if items and planning:
            mine = assertions(p, system.id, kept, code=False)
            out.append(_planning_draft(system.id, planning, items, mine))
    return [*out, _db_draft(columns)] if columns else out


def rendered(p: Pinned, system: str) -> list[ContractDraft]:
    """The structural drafts one system's proposed reads render to, for Simulate's
    View model change and View DDL (design gap G5): the planning-model change list,
    and the database's (the ADR 0013 stub until its plugin renders the DDL). No
    assertions: those are the contract's."""
    planning = p.frame.proposed.planning if p.frame.proposed else None
    found = reads(p, system)
    items = [o for o in found if isinstance(o, ProposedLineItem)]
    columns = [o for o in found if isinstance(o, ProposedColumn)]
    out = [_planning_draft(system, planning, items, [])] if items and planning else []
    return [*out, _db_draft(columns)] if columns else out


def assertion_problems(found: Sequence[Assertion], system: str, p: Pinned) -> list[str]:
    """Rule 3 on assertions: each expected output equals the cell's shown to-be and
    one run's output; each input its stored record's value or the scenario's
    ``sets``."""
    problems: list[str] = []
    sets = {s.id: s.sets for s in p.frame.scenarios}
    for a in found:
        cell = p.shown(a.scenario, system)
        shown = cell.to_be if cell else None
        ran = any(same_outputs(a.expected, o) for o in p.ran(a.scenario, system))
        if shown is None or not same_outputs(a.expected, shown) or not ran:
            problems.append(
                f"{system} {a.scenario}: an expected figure isn't a run output"
            )
        record = p.records.get(a.record_id)
        given = {**(record.values if record else {}), **sets.get(a.scenario, {})}
        if given.keys() != a.inputs.keys() or not matches(a.inputs, given):
            problems.append(f"{system} {a.scenario}: an input isn't the stored record")
    return problems


def pins(p: Pinned) -> list[ProposedPin]:
    """Each system's proposed objects read, with the sha256 of their canonical JSON."""
    out: list[ProposedPin] = []
    for system in p.matrix.systems:
        found = reads(p, system.id)
        if found:
            dumped = [o.model_dump(mode="json") for o in found]
            text = json.dumps(dumped, sort_keys=True, separators=(",", ":"))
            digest = hashlib.sha256(text.encode()).hexdigest()
            out.append(ProposedPin(system=system.id, objects=found, sha256=digest))
    return out


def roles(p: Pinned, system: str) -> list[SystemRole]:
    """A system's roles, as Simulate and the contract both show them: a change target
    when its canonical logic says a change is needed, else a consumer; and a reader
    of new structure when its canonical to-be reads a proposed object.

    Note: ``data_source`` joins with the connected database's read (ADR 0013)."""
    logic = p.logic(system)
    found: list[SystemRole] = [
        "change_target" if logic and logic.change.needed else "consumer"
    ]
    return [*found, "new_structure"] if reads(p, system) else found


def systems(
    p: Pinned, found: Sequence[ContractDraft], kept: Sequence[Outcome]
) -> list[TouchedSystem]:
    """Every system the simulation ran, a change target or a consumer, with the objects
    its canonical run cites or reads; then the database when a column is proposed.
    Risk's "systems touched" is this list. ``change_kinds`` are the kinds of its
    drafts: empty for a change target whose run wrote none.

    Note: a connected database as ``data_source`` joins with ADR 0013's read;
    records are generated until then."""
    out: list[TouchedSystem] = []
    for s in p.matrix.systems:
        logic = p.logic(s.id)
        cited = (
            [c.ref for c in (*logic.as_is.cites, *logic.to_be.cites)] if logic else []
        )
        new = reads(p, s.id)
        target = bool(logic and logic.change.needed)
        kind = "function" if s.kind == "code" else "line_item"
        mine = assertions(p, s.id, kept, code=s.kind == "code") if target or new else []
        out.append(
            TouchedSystem(
                id=s.id,
                label=s.label,
                kind=s.kind,
                source=f"{_SOURCE[s.kind]}@{s.commit}",
                roles=roles(p, s.id),
                touched=[Touched(ref=r, kind=kind) for r in dict.fromkeys(cited)]
                + [Touched(ref=o.id, kind="proposed") for o in new],
                change_kinds=list(
                    dict.fromkeys(d.kind for d in found if d.system == s.id)
                ),
                assertions=mine,
                assertion_count=len(mine),
            )
        )
    if any(d.system == DATABASE for d in found):
        cols = {
            o.id
            for s in p.matrix.systems
            for o in reads(p, s.id)
            if isinstance(o, ProposedColumn)
        }
        out.append(
            TouchedSystem(
                id=DATABASE,
                label="Database",
                kind="database",
                source="schema@proposed",
                roles=["change_target", "new_structure"],
                touched=[Touched(ref=c, kind="proposed") for c in sorted(cols)],
                change_kinds=["db_schema"],
                assertions=[],
                assertion_count=0,
            )
        )
    return out
