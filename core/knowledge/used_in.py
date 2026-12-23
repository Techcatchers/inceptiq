"""Where an entry is used (ADR 0017 §2): a reverse lookup on its ``ref`` over a
project's contract versions and latest explorations. Pure over rows, which the
contract build and the explore stage wrote: a row that doesn't parse raises.

Note: every project row is read and intersected in Python (a few dozen); a GIN
index on the JSON is the upgrade if a project holds thousands."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, JsonValue

from core.db.cr_rows import ContractRow
from core.knowledge.kb_schemas import UsedIn, UsedInContract, UsedInExploration


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Ref(_Loose):
    ref: str


class _System(_Loose):
    label: str
    touched: list[_Ref] = []


class _Impact(_Loose):
    symbols: list[_Ref] = []


class _Mapped(_Loose):
    impact: _Impact


def _systems(row: ContractRow) -> list[_System]:
    return [_System.model_validate(s) for s in row.systems]


def _chosen(impact: Sequence[JsonValue]) -> set[str]:
    found = [_Mapped.model_validate(m) for m in impact]
    return {s.ref for m in found for s in m.impact.symbols}


def used_in(
    ref: str,
    contracts: Sequence[ContractRow],
    impacts: Sequence[tuple[str, str, Sequence[JsonValue]]],
) -> UsedIn:
    """The contract versions whose systems touch ``ref``, and the CRs whose latest
    ``ok`` exploration chose it (``impacts`` is ``(cr_id, title, impact)``)."""
    return UsedIn(
        contracts=[
            UsedInContract(
                cr=row.cr_id, version=row.version, status=row.status, system=s.label
            )
            for row in contracts
            for s in _systems(row)
            if any(t.ref == ref for t in s.touched)
        ],
        explorations=[
            UsedInExploration(cr=cr_id, title=title)
            for cr_id, title, impact in impacts
            if ref in _chosen(impact)
        ],
    )
