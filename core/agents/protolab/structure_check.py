"""Check 9 (ADR 0012 §3): the proposed structure is typed, points only at what was sent
or proposed, clashes with nothing, and the record schema and the scenarios use it as
declared, and database structure is proposed only where a database or a data model
was sent (CR-1061, 21 Nov). Pure."""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from core.agents.protolab.checks import field_problem
from core.agents.protolab.pieces import Piece
from core.agents.protolab.schemas import FieldType, Frame, RecordField
from core.agents.protolab.structure import (
    MAX_PROPOSED,
    ProposedColumn,
    ProposedDatabase,
    ProposedLineItem,
    ProposedList,
    ProposedModel,
    ProposedModule,
    ProposedPlanning,
    ProposedProperty,
    ProposedTable,
    Why,
)

COLUMN_TYPES: Mapping[FieldType, frozenset[str]] = {
    "int": frozenset({"integer", "bigint"}),
    "decimal": frozenset({"numeric", "integer", "bigint"}),
    "str": frozenset({"text", "uuid"}),
    "date": frozenset({"date", "timestamp"}),
    "bool": frozenset({"boolean"}),
    "enum": frozenset({"text"}),
}
_MODEL_PATH = re.compile(r"(^|/)(migrations?|alembic|models?)(/|\.py$)|\.sql$", re.I)
_MODEL_TEXT = re.compile(
    r"\b(CREATE|ALTER) TABLE\b|\bINSERT INTO\b|\bSELECT\b.+\bFROM\b|__tablename__"
    r"|\b(mapped_column|Column|ForeignKey)\(|\b(models|db)\.Model\b|\.db\."
)
"""The secondary signal, beside the code index's (``SystemIn.data_model``): a slice that
holds a data model or reads a database, by its path (models, migrations, SQL) or its
text (SQL in capitals, an ORM's table, column or model, ``.db.`` access). Note:
lexical, on the slices sent only."""
NO_DATABASE = (
    "propose no database tables or columns: no database is connected and no system"
    " has a data model (ORM models, a schema or migrations). Put what the change needs"
    " in the code instead: a new input or computed field on the record (not marked"
    " proposed), or a param for a constant or setting, in a function or file of the"
    " repo you were sent"
)
LINE_ITEM_FORMATS: Mapping[FieldType, str] = {
    "int": "number",
    "decimal": "number",
    "str": "text",
    "date": "date",
    "bool": "boolean",
    "enum": "list:",
}


@dataclass(frozen=True)
class Known:
    """What exists and was sent: a connected database's tables and their columns, and
    the planning models, modules, line items (``<module>.<name>``) and lists."""

    tables: Mapping[str, frozenset[str]] = field(
        default_factory=dict[str, frozenset[str]]
    )
    models: frozenset[str] = frozenset()
    modules: frozenset[str] = frozenset()
    line_items: frozenset[str] = frozenset()
    lists: frozenset[str] = frozenset()
    data_model: bool = False
    """A code slice sent holds a data model or reads a database (``data_model``)."""

    def objects(self) -> set[str]:
        columns = {f"{t}.{c}" for t, cs in self.tables.items() for c in cs}
        return {*self.tables, *columns, *self.modules, *self.line_items}


def data_model(pieces: Iterable[Piece]) -> bool:
    """Whether any code slice holds a data model or reads a database."""
    return any(
        p.module is None
        and (_MODEL_PATH.search(p.path) or _MODEL_TEXT.search(p.text()))
        for p in pieces
    )


def _database(d: ProposedDatabase, known: Known) -> list[str]:
    tables = {t.name for t in d.tables}
    columns = {c.id for c in d.columns}
    problems = [
        f"proposed table {t} already exists" for t in tables & set(known.tables)
    ]
    for c in d.columns:
        if c.table not in tables and c.table not in known.tables:
            problems.append(f"proposed column {c.id}: no table {c.table}")
        if c.name in known.tables.get(c.table, frozenset()):
            problems.append(f"proposed column {c.id} already exists")
        ref = c.references
        if ref is not None:
            target = f"{ref.table}.{ref.column}"
            sent = ref.column in known.tables.get(ref.table, frozenset())
            if not sent and target not in columns:
                problems.append(f"proposed column {c.id}: {target} doesn't exist")
    for t in d.tables:
        problems += [
            f"proposed table {t.name}: key {k} isn't one of its columns"
            for k in t.key
            if f"{t.name}.{k}" not in columns
        ]
    for i in d.indexes:
        have = known.tables.get(i.table, frozenset()) | {
            c.name for c in d.columns if c.table == i.table
        }
        problems += [
            f"proposed index on {i.table}: no column {c}"
            for c in i.columns
            if c not in have
        ]
    return problems


def _list_ok(fmt: str, lists: set[str]) -> bool:
    return not fmt.startswith("list:") or fmt.removeprefix("list:") in lists


def _planning(p: ProposedPlanning, known: Known) -> list[str]:
    models = known.models | {m.name for m in p.models}
    modules = known.modules | {m.name for m in p.modules}
    lists = set(known.lists | {x.name for x in p.lists})
    problems = [
        f"proposed model {m.name} already exists"
        for m in p.models
        if m.name in known.models
    ]
    problems += [
        f"proposed module {m.name} already exists"
        for m in p.modules
        if m.name in known.modules
    ]
    problems += [
        f"proposed list {x.name} already exists"
        for x in p.lists
        if x.name in known.lists
    ]
    problems += [
        f"proposed module {m.name}: no model {m.model}"
        for m in p.modules
        if m.model not in models
    ]
    for i in p.line_items:
        if i.id in known.line_items:
            problems.append(f"proposed line item {i.id} already exists")
        if i.module not in modules:
            problems.append(f"proposed line item {i.id}: no module {i.module}")
        if not _list_ok(i.format, lists):
            problems.append(f"proposed line item {i.id}: no list for {i.format}")
        problems += [
            f"proposed line item {i.id}: no list {d}"
            for d in i.dimensions
            if d not in lists
        ]
    for x in p.properties:
        if x.list not in lists:
            problems.append(f"proposed property {x.name}: no list {x.list}")
        if not _list_ok(x.format, lists):
            problems.append(f"proposed property {x.name}: no list for {x.format}")
    return problems


def _compatible(spec: RecordField, target: ProposedColumn | ProposedLineItem) -> bool:
    if isinstance(target, ProposedColumn):
        return target.type in COLUMN_TYPES[spec.type]
    return target.format.startswith(LINE_ITEM_FORMATS[spec.type])


def _uses(frame: Frame) -> list[str]:
    """The record schema and the scenarios against the proposed fields."""
    proposed = frame.proposed.fields() if frame.proposed else {}
    problems: list[str] = []
    for spec in frame.record_schema.fields:
        if spec.proposed is None:
            continue
        target = proposed.get(spec.proposed)
        if target is None:
            problems.append(f"field {spec.name}: {spec.proposed} isn't proposed")
        elif not _compatible(spec, target):
            problems.append(f"field {spec.name}: its type doesn't fit {spec.proposed}")
    specs = {f.name: f for f in frame.record_schema.fields}
    for s in frame.scenarios:
        for name, value in s.sets.items():
            spec = specs.get(name)
            if spec is None or spec.proposed is None:
                problems.append(f"scenario {s.id} sets {name}, which isn't proposed")
            elif (
                problem := field_problem(f"scenario {s.id}", spec, value)
            ) is not None:
                problems.append(problem)
    return problems


def _key(o: Why) -> tuple[str, str] | None:
    """An object's kind and name, for the clash check; None for indexes and alters."""
    match o:
        case ProposedColumn() | ProposedLineItem():
            return type(o).__name__, o.id
        case ProposedProperty():
            return "property", f"{o.list}.{o.name}"
        case ProposedTable() | ProposedModel() | ProposedModule() | ProposedList():
            return type(o).__name__, o.name
        case _:
            return None


def structure_problems(frame: Frame, known: Known) -> list[str]:
    """Check 9. Empty when the frame proposes nothing and uses nothing proposed."""
    problems = _uses(frame)
    proposed = frame.proposed
    if proposed is None:
        return problems
    objects = proposed.objects()
    if len(objects) > MAX_PROPOSED:
        problems.append(f"at most {MAX_PROPOSED} proposed objects, not {len(objects)}")
    named = [_key(o) for o in objects]
    problems += [
        f"{kind} {name} is proposed twice"
        for (kind, name), n in Counter(k for k in named if k).items()
        if n > 1
    ]
    alters = [*(proposed.database.alter if proposed.database else [])]
    alters += proposed.planning.alter if proposed.planning else []
    sent = known.objects()
    problems += [
        f"alter names {a.target}, which wasn't sent"
        for a in alters
        if a.target not in sent
    ]
    if proposed.database and not (known.tables or known.data_model):
        problems.append(NO_DATABASE)
    elif proposed.database:
        problems += _database(proposed.database, known)
    if proposed.planning:
        problems += _planning(proposed.planning, known)
    return problems
