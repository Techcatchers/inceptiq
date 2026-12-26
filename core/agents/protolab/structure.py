"""The frame's typed building blocks shared by the schemas and the checks: a connected
database's query (ADR 0012 §3a) and the **proposed structure** (§3b), the tables,
columns, line items and lists a to-be needs that don't exist yet. Check 9 is in
``structure_check.py``.

Each proposed object names itself by an ID a record field points at (``proposed``):
a column is ``<table>.<column>``, a line item ``<module>.<name>``.
"""

from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    model_validator,
)

from core.agents.clip import clipping

type Scalar = bool | int | float | str | None
"""A record field, a param or an output value, as JSON carries it."""
Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
MAX_LABEL = 200
"""A label or a plain-language line, at most (the prompts render it)."""
Label = Annotated[str, StringConstraints(min_length=1, max_length=MAX_LABEL)]
Prose = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_LABEL), clipping(MAX_LABEL)
]
"""A ``Label`` written for people to read (a why, a line, a title): over the cap it is
clipped at a word, never refused (``core.agents.clip``, 0.6.1). A name stays a
``Label``."""
MAX_FILTERS = 10
"""Filters per scenario on a connected read, as ADR 0013's ``RowQuery.where``."""
MAX_PROPOSED = 20
"""Proposed objects in all (§3b's cap)."""


class Out(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Tried(Out):
    """What exploration searched with and looked at (ADR 0016 §3, §7 P4): the
    request's words, the systems' own (code and planning), and the areas' labels."""

    query_terms: list[str]
    terms: list[str]
    areas: list[str]


class Finding(Out):
    """No system holds the logic: an outcome, not an error (ADR 0012, Consequences)."""

    kind: Literal["no_logic"]
    read: list[str]
    """What was read: the repos and models, by name."""
    tried: Tried | None = None
    """Null when the CR's exploration stored no link."""


class SourceSlice(Out):
    """A function's lines or a line item's formula, as sent to PROTOLAB: the repo's
    or the model's text, shown as code only, never as markup."""

    ref: str
    path: str
    start_line: PositiveInt
    text: str


class Guess(Out):
    """An assumed param the guess check found (§5)."""

    param: str
    status: Literal["asked", "unresolved", "not_exercised"]
    """Asked once; still assumed after the one round (a finding); or it changes
    nothing."""
    question: str | None = None
    """The asked question's label."""


class ColumnRef(Out):
    table: str
    column: str


type FilterOp = Literal["eq", "ne", "lt", "le", "gt", "ge", "in", "is_null", "not_null"]


class Filter(Out):
    column: ColumnRef
    op: FilterOp
    value: Scalar | list[Scalar] = None
    """A list for ``in``; none for ``is_null`` and ``not_null``; one value otherwise."""

    @model_validator(mode="after")
    def _value_fits(self) -> Self:
        many, none = self.op == "in", self.op in {"is_null", "not_null"}
        if none and self.value is not None:
            msg = f"{self.op} takes no value"
            raise ValueError(msg)
        if many != isinstance(self.value, list):
            msg = "in takes a list of values, every other op one value"
            raise ValueError(msg)
        if not none and not many and self.value is None:
            msg = f"{self.op} needs a value"
            raise ValueError(msg)
        return self


class RecordQuery(Out):
    """How a connected database's rows fill ``record_schema`` (§3a, ADR 0013's shape);
    the plugin owns the SQL."""

    table_map: dict[str, ColumnRef]
    """Each record field's column."""
    filters: dict[str, Annotated[list[Filter], Field(max_length=MAX_FILTERS)]]
    """Each scenario ID's filters, as many as a ``RowQuery.where`` holds."""


# -- proposed structure (§3b) --------------------------------------------------------

# Note: ADR 0013's ColumnType (without ``other``) once its SDK lands on main.
type ColumnType = Literal[
    "integer", "bigint", "numeric", "text", "boolean", "date", "timestamp", "uuid"
]
LineItemFormat = Annotated[
    str, StringConstraints(pattern=r"^(number|boolean|date|text|list:.+)$")
]
"""A line item's format: ``number``, ``boolean``, ``date``, ``text`` or ``list:<list>``."""


class Why(Out):
    why: Prose
    decisions: list[str] = Field(default_factory=list[str])
    """The decision labels that need it."""


class ProposedTable(Why):
    name: Name
    key: list[Name] = Field(default_factory=list[Name])
    """Its primary key's columns, each a proposed column of this table."""


class ProposedColumn(Why):
    table: Label
    """A sent table by its ref (``<schema>.<name>``, as its database spells it) or a
    proposed one by its name; check 9 refuses any other."""
    name: Name
    type: ColumnType
    nullable: bool = True
    default: Scalar = None
    references: ColumnRef | None = None
    """A foreign key: a sent table's column, or a proposed one."""

    @property
    def id(self) -> str:
        return f"{self.table}.{self.name}"


class ProposedIndex(Why):
    table: Label
    """As a proposed column's."""
    columns: Annotated[list[Name], Field(min_length=1)]
    unique: bool = False


class Alter(Why):
    """A change to something that exists: structure only, never a value."""

    target: str
    """A sent table, column, module or line item."""
    change: Prose


class ProposedDatabase(Out):
    tables: list[ProposedTable] = Field(default_factory=list[ProposedTable])
    columns: list[ProposedColumn] = Field(default_factory=list[ProposedColumn])
    indexes: list[ProposedIndex] = Field(default_factory=list[ProposedIndex])
    alter: list[Alter] = Field(default_factory=list[Alter])


class ProposedModel(Why):
    name: Label


class ProposedModule(Why):
    model: str
    """A sent model or a proposed one."""
    name: Label


class ProposedLineItem(Why):
    module: str
    """A sent module or a proposed one."""
    name: Label
    format: LineItemFormat
    dimensions: list[str] = Field(default_factory=list[str])
    """Lists, each sent or proposed."""
    default: Scalar = None

    @property
    def id(self) -> str:
        return f"{self.module}.{self.name}"


class ProposedList(Why):
    name: Label


class ProposedProperty(Why):
    list: str
    name: Label
    format: LineItemFormat


class ProposedPlanning(Out):
    models: list[ProposedModel] = Field(default_factory=list[ProposedModel])
    modules: list[ProposedModule] = Field(default_factory=list[ProposedModule])
    line_items: list[ProposedLineItem] = Field(default_factory=list[ProposedLineItem])
    lists: list[ProposedList] = Field(default_factory=list[ProposedList])
    properties: list[ProposedProperty] = Field(default_factory=list[ProposedProperty])
    alter: list[Alter] = Field(default_factory=list[Alter])


class Proposed(Out):
    database: ProposedDatabase | None = None
    planning: ProposedPlanning | None = None

    def objects(self) -> list[Why]:
        """Every proposed object and alteration, for the cap and the clash check."""
        found: list[Why] = []
        if self.database:
            d = self.database
            found += [*d.tables, *d.columns, *d.indexes, *d.alter]
        if self.planning:
            p = self.planning
            found += [*p.models, *p.modules, *p.line_items, *p.lists, *p.properties]
            found += p.alter
        return found

    def fields(self) -> dict[str, ProposedColumn | ProposedLineItem]:
        """What a record field may name as ``proposed``: columns and line items."""
        out: dict[str, ProposedColumn | ProposedLineItem] = {}
        if self.database:
            out |= {c.id: c for c in self.database.columns}
        if self.planning:
            out |= {i.id: i for i in self.planning.line_items}
        return out
