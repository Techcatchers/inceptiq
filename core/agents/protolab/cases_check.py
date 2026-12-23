"""Run 2's cases against Run 1's skeleton (ADR 0012 §12.4), by code. Pure: no model, no
sandbox. ``problems`` is the one retry's rule; ``union`` adds what it accepted to the
frame, renamed and deduplicated.

The nine rules, as built:
1. **Shape:** each record against Run 1's ``record_schema`` (check 2); an unknown or a
   missing field is refused, and a proposed field is set only through ``sets``.
2. **Params:** ``exercises`` name only the skeleton's params or a sent label, each with
   alternatives to try. ``Cases`` has no params, so none is added, renamed or re-valued
   (check 7 holds by construction).
3. **Boundaries:** check 3 against the skeleton's param values.
4. **Figures:** check 8 on titles and ``sets``.
5. **IDs:** every record and scenario ID once; a scenario names one of the reply's own
   records, and every record is named by a scenario. Code renames them ``R2-01`` on (``union``), so none collides with ``row:``,
   ``K-`` or the frame's.
6. **Duplicates:** a record equal to one already in the union on every field but its
   ID (values by ``same``) is dropped and its scenarios point at the twin; a scenario
   then equal to one already there (record, ``sets``) is dropped. Both are listed,
   apart.
7. **Records only:** Run 2's records are generated: ``union`` runs after the read.
8. **Claims:** check 5 after the pick, on the picked runs (``core.cr.prototype``).
9. **One retry:** the runtime's, with these problems; refused twice adds nothing.
"""

from collections.abc import Mapping, Sequence

from core.agents.protolab.accept import frame_problems
from core.agents.protolab.case_schemas import RUN2_PREFIX, Cases, CaseScenario
from core.agents.protolab.checks import same
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import Frame, Record, Scalar, Scenario


def _as_frame(cases: Cases, frame: Frame) -> Frame:
    """The skeleton with the cases as its records and scenarios, so the frame's own
    checks hold them (rules 1 to 4). Not validated: ``problems`` checks the IDs."""
    scenarios = [Scenario.model_validate(s.model_dump()) for s in cases.scenarios]
    return frame.model_copy(
        update={"records": cases.records, "scenarios": scenarios, "record_query": None}
    )


def _ids(cases: Cases) -> list[str]:
    records = [r.get("id") for r in cases.records]
    problems = [
        f"record {i}: give every record a text id"
        for i, r in enumerate(records, 1)
        if not isinstance(r, str)
    ]
    for kind, ids in (
        ("record", [str(r) for r in records]),
        ("scenario", [s.id for s in cases.scenarios]),
    ):
        twice = sorted({i for i in ids if ids.count(i) > 1})
        problems += [f"{kind} id {i} is given more than once" for i in twice]
    mine = {r for r in records if isinstance(r, str)}
    problems += [
        f"scenario {s.id} names record {s.record_id}: name one of your own records"
        for s in cases.scenarios
        if s.record_id not in mine
    ]
    named = {s.record_id for s in cases.scenarios}
    problems += [
        f"record {r} is named by no scenario: name it, or leave it out"
        for r in sorted(mine - named)
    ]
    return problems


def problems(cases: Cases, frame: Frame, inputs: Inputs) -> list[str]:
    """Why code refuses ``cases`` against the accepted ``frame``; empty to accept. The
    skeleton itself passed these checks, so every problem is the cases'."""
    if not cases.records and not cases.scenarios:
        return []  # nothing the frame misses: an honest answer
    found = _ids(cases)
    proposed = {f.name for f in frame.record_schema.fields if f.proposed}
    found += [
        f"record {r.get('id')}: {name} is proposed: set it in a scenario's sets"
        for r in cases.records
        for name in sorted(proposed & r.keys())
    ]
    return found + frame_problems(_as_frame(cases, frame), inputs, last=True)


def _equal(a: Mapping[str, Scalar], b: Mapping[str, Scalar]) -> bool:
    """Every field but ``id`` the same, by value as code compares them."""
    x = {k: v for k, v in a.items() if k != "id"}
    y = {k: v for k, v in b.items() if k != "id"}
    return x.keys() == y.keys() and all(same(v, y[k]) for k, v in x.items())


def _names(taken: set[str], count: int) -> list[str]:
    """``R2-01`` on, skipping any the frame already holds."""
    out: list[str] = []
    n = 0
    while len(out) < count:
        n += 1
        name = f"{RUN2_PREFIX}{n:02d}"
        if name not in taken:
            out.append(name)
    return out


def _same_case(s: CaseScenario, others: Sequence[Scenario | CaseScenario]) -> bool:
    return any(o.record_id == s.record_id and _equal(o.sets, s.sets) for o in others)


def union(cases: Cases, frame: Frame) -> tuple[Frame, Cases, list[str], list[str]]:
    """``frame`` (Run 1's, kept records in) with the accepted ``cases`` added, renamed
    ``R2-NN``; returns the union, the cases as added, and the record and scenario IDs
    (renamed) dropped as duplicates. ``cases`` passed ``problems``."""
    records: list[Record] = list(frame.records)
    taken = {str(r.get("id")) for r in records} | {s.id for s in frame.scenarios}
    rec_names = dict(
        zip(
            (str(r["id"]) for r in cases.records),
            _names(taken, len(cases.records)),
            strict=True,
        )
    )
    dropped: list[str] = []
    twins: list[str] = []
    points: dict[str, str] = {}
    added_records: list[Record] = []
    for r in cases.records:
        name = rec_names[str(r["id"])]
        twin = next((o for o in records if _equal(o, r)), None)
        if twin is not None:
            points[name] = str(twin["id"])
            twins.append(name)
            continue
        renamed = {**r, "id": name}
        records.append(renamed)
        added_records.append(renamed)
        points[name] = name
    scenarios: list[Scenario] = list(frame.scenarios)
    added: list[CaseScenario] = []
    names = _names(taken, len(cases.scenarios))  # a record and a scenario may share one
    for s, name in zip(cases.scenarios, names, strict=True):
        moved = s.model_copy(
            update={"id": name, "record_id": points[rec_names[s.record_id]]}
        )
        if _same_case(moved, scenarios):
            dropped.append(name)
            continue
        scenarios.append(Scenario.model_validate(moved.model_dump()))
        added.append(moved)
    accepted = Cases(records=added_records, scenarios=added)
    merged = frame.model_copy(update={"records": records, "scenarios": scenarios})
    return merged, accepted, twins, dropped
