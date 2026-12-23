"""What PROTOLAB reads (ADR 0012 §3), built by code from the CR and its systems. The
agent renders it as delimited data; the checks hold the replies to it."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from core.agents.protolab.figures import Sources
from core.agents.protolab.pieces import Piece
from core.agents.protolab.schemas import (
    OutputSpec,
    Param,
    Record,
    RecordSchema,
    Scalar,
    SystemRef,
)
from core.integrations.table_sync import StoredTable


@dataclass(frozen=True)
class SystemIn:
    """A system whose logic PROTOLAB derives: a repo's chosen functions, or a planning
    model's line items."""

    ref: SystemRef
    pieces: tuple[Piece, ...]
    data_model: bool = False
    """The code index found a data model in this repo (exploration's
    ``impact.data_models``: ORM or schema files, ``**/doctype/*/*.json``): check 9 then
    lets the frame propose database structure (CR-1061)."""


@dataclass(frozen=True)
class DecisionIn:
    """A decision in force: its label (``D3``), its key, its question and value, and
    its question's options (so the frame can price them, ``by_option``)."""

    label: str
    key: str
    question: str
    value: str
    options: Mapping[str, str] = field(default_factory=dict[str, str])

    @property
    def text(self) -> str:
        return f"{self.question}: {self.value}"


@dataclass(frozen=True)
class QuestionIn:
    """An open question with its options."""

    label: str
    text: str
    options: Mapping[str, str]


@dataclass(frozen=True)
class SignedParam:
    """A signed contract's param as the frame sees it: its name and value, and whether
    that contract decided it (``signed_check.DECIDED``). Never its source's text or
    labels, which are that CR's."""

    name: str
    value: Scalar
    decided: bool


@dataclass(frozen=True)
class Signed:
    """A signed contract this CR overlaps, as the frame's ``<signed>`` block shows it
    (ADR 0015 §4): its skeleton only, the record schema, outputs and params with their
    values and whether it decided each. Never a record, a row, a signed figure or a
    param's source: code adds the signed scenarios after the frame."""

    contract: str
    """``CR-1042 v2``, as a ``{contract}`` param source names it."""
    record_schema: RecordSchema
    outputs: tuple[OutputSpec, ...]
    params: tuple[SignedParam, ...]


@dataclass(frozen=True)
class Inputs:
    request: str
    card: str
    """The card as JSON: what LOGIQ understood and the slots."""
    decisions: tuple[DecisionIn, ...] = ()
    questions: tuple[QuestionIn, ...] = ()
    bound: tuple[Param, ...] = ()
    """Every answered ``rules.*`` decision as a fixed param (§3 check 7)."""
    systems: tuple[SystemIn, ...] = ()
    kept: tuple[Record, ...] = ()
    """Records a person kept (§4): fixed, never regenerated."""
    tables: tuple[StoredTable, ...] = ()
    """A connected database's tables (§3a, ``table_list``): names, types, keys,
    comments and code lists, never a row. Business-controlled text: data."""
    signed: tuple[Signed, ...] = ()
    """The skeletons of the signed contracts whose scenarios run again (ADR 0015 §4),
    newest first: check 10 keeps them."""

    def sources(self) -> Sources:
        options = {q.label: q.options for q in self.questions}
        options |= {d.label: d.options for d in self.decisions}
        return Sources(
            request=self.request,
            decisions={d.label: d.text for d in self.decisions},
            options=options,
            signed=tuple(p.value for s in self.signed for p in s.params),
        )

    def pieces(self) -> dict[str, Piece]:
        return {p.ref: p for s in self.systems for p in s.pieces}

    def table_map(self) -> dict[str, StoredTable]:
        return {t.ref: t for t in self.tables}

    def names(self) -> set[str]:
        """Every object sent, by id and by name (check 8 reads none as a figure): each
        system's id and label, each piece's ref, path and name, and the planning
        structure's models, modules, line items (``<module>.<name>``) and lists."""
        pieces = [p for s in self.systems for p in s.pieces]
        return {
            *(s.ref.id for s in self.systems),
            *(s.ref.label for s in self.systems),
            *(t.ref for t in self.tables),
            *(
                n
                for p in pieces
                for n in (p.ref, p.path, p.name, p.model, p.module)
                if n
            ),
            *(f"{p.module}.{p.name}" for p in pieces if p.module and p.name),
            *(x for p in pieces for x in p.applies_to),
        }

    def labels(self) -> set[str]:
        return {d.label for d in self.decisions} | {q.label for q in self.questions}
