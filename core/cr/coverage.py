"""Coverage (ADR 0015 §3, §6): which closed contracts a CR overlaps, by exact refs, and
which of their systems a later close replaced. Pure: it reads row types, never a
repository, the sandbox or a model.

- **A baseline** is ``(cr, version, system)``: one system a closed contract version
  changed (``change_target``) that is still in force, its refs shared with the CR.
- **In force:** no closed version's ``inherits`` names that ``(cr, version, system)``.
  Every version in force whose refs meet the CR's on a system is kept (a system is a
  whole repo, so disjoint contracts on it stand side by side), newest first.
- **Never** the CR itself or a CR that follows it, directly or through its follow-ups.
- **A follow-up always inherits its parent's systems**, through the parent's lineage
  only: from the version it follows, each system steps to the version that replaced it
  there, until none did; that one is added whatever its refs (question 11).

The snapshots (``exploration.baselines``, ``simulation.baselines``) store ``Baseline``;
a simulation's adds the inherited cases and their results (``core.cr.prototype.
inherited``). ``stale`` is read on demand and never stored.

``# Note:`` the project's closed versions are scanned in Python (one query in
``bundle``); a ``contract_ref`` table or a GIN index on ``contract.systems`` once a
project holds hundreds.
"""

import uuid
from collections.abc import Collection, Mapping, Sequence
from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from core.db.cr_rows import (
    ClosedContract,
    ContractRow,
    CrRow,
    SimulationRow,
)
from core.db.rows import Row

CHANGE_TARGET = "change_target"
type Key = tuple[str, int, str]
"""``(cr, version, system)``."""
type Result = Literal["same", "changed"]
type Value = bool | int | float | str | None
"""An output value, as ``core.agents.protolab``'s ``Scalar``."""


class _Touched(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ref: str


class _System(BaseModel):
    """What coverage reads of a stored ``TouchedSystem``."""

    model_config = ConfigDict(extra="ignore")
    id: str
    label: str = ""
    roles: list[str] = Field(default_factory=list[str])
    touched: list[_Touched] = Field(default_factory=list[_Touched])


class _Source(BaseModel):
    model_config = ConfigDict(extra="ignore")
    ref: str


class _SystemRead(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    sources: list[_Source] = Field(default_factory=list[_Source])


class _Matrix(BaseModel):
    model_config = ConfigDict(extra="ignore")
    systems: list[_SystemRead] = Field(default_factory=list[_SystemRead])


class InheritedCase(Row):
    """One signed scenario run again as a regression case (ADR 0015 §4)."""

    id: str
    """Code's ``I-01``, never a model's."""
    signed_id: str
    """Its scenario in the baseline's contract."""
    title: str = ""
    """Its scenario's title there, frozen with the case."""
    expected: dict[str, Value]
    """The signed outputs this frame still has."""
    result: Result | None = None
    """By code, on this system's picked to-be: null until the run ends, and when the
    cell has no figure (a close call or split, a failed call)."""
    explained_by: list[str] = Field(default_factory=list[str])
    """The params (by name) and decisions (by label) the picked to-be trace ``uses``
    that differ from the baseline; empty on a ``changed`` case reads "not explained by
    this request's decisions"."""


class LeftOut(Row):
    signed_id: str
    reason: str
    """``schema_moved: <field>`` (it fails check 2 on the new record schema),
    ``outputs_gone`` (it shares no output), ``no_record`` (its record isn't stored) or
    ``cap`` (past ``MAX_INHERITED``)."""


class Baseline(Row):
    """One system of a closed contract version a CR overlaps (§3)."""

    cr: str
    version: int
    system: str
    label: str = ""
    title: str = ""
    """The baseline CR's title, as it closed."""
    refs: list[str]
    """The refs both touch; empty for a follow-up's parent with none shared."""
    closed_at: AwareDatetime
    approved_alone: bool = False
    """The baseline's version closed on its requester's approval alone: it brings no
    signer in (§5)."""
    signed_by: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    """The departments that signed the baseline's version (its frozen set)."""
    scenarios: list[InheritedCase] = Field(default_factory=list[InheritedCase])
    left_out: list[LeftOut] = Field(default_factory=list[LeftOut])
    explains: dict[str, str] = Field(default_factory=dict[str, str])
    """The new frame's params this CR's request, decisions or questions changed from
    the baseline's (or brought in), each with how ``explained_by`` names it (the
    param, or the decision it binds); ``core.cr.prototype.explained``."""
    fresh: list[str] = Field(default_factory=list[str])
    """Those of ``explains`` new to the frame: one explains a case only when it moved
    a figure on that record."""
    unruled: list[str] = Field(default_factory=list[str])
    """The decimal outputs the baseline's pinned frame rounds by no rule (signed before
    PROTOLAB 0.7.0): ``inherited.compare`` rounds their signed figures by this frame's
    rule before comparing."""

    @property
    def key(self) -> Key:
        return self.cr, self.version, self.system

    @property
    def changed(self) -> list[str]:
        """The signed scenarios this system changes on."""
        return [c.signed_id for c in self.scenarios if c.result == "changed"]


class ReplacedBy(Row):
    system: str
    cr: str
    version: int
    at: AwareDatetime


class Replacement(Row):
    """``contract_replaced`` on the parent (§6): what ``lineage.after_signed`` writes."""

    cr: str
    """The parent."""
    reason: str
    data: dict[str, JsonValue]
    """``{version, by: {cr, version}, systems, changed}``."""


class Card(Row):
    """One baseline version, for the stale card and the overlap flag."""

    cr: str
    version: int
    title: str
    closed_at: AwareDatetime


class _Lineage(Protocol):
    @property
    def cr(self) -> CrRow: ...
    @property
    def closed(self) -> Sequence[ClosedContract]: ...


def stored(raw: Sequence[JsonValue]) -> list[Baseline]:
    """A snapshot column (``exploration.baselines``, ``simulation.baselines``,
    ``contract.inherits``) as baselines."""
    return [Baseline.model_validate(x) for x in raw]


class _HasSystems(Protocol):
    @property
    def systems(self) -> list[JsonValue]: ...


def changed_systems(row: _HasSystems) -> list[_System]:
    """The systems a version changed: only these can be inherited or replaced."""
    found = [_System.model_validate(x) for x in row.systems]
    return [s for s in found if CHANGE_TARGET in s.roles]


def replacers(closed: Sequence[ClosedContract]) -> dict[Key, ClosedContract]:
    """Each replaced ``(cr, version, system)``, with the first close that replaced it."""
    out: dict[Key, ClosedContract] = {}
    for c in closed:
        for b in stored(c.inherits):
            out.setdefault(b.key, c)
    return out


def _followers(cr_id: str, closed: Sequence[ClosedContract]) -> set[str]:
    """The CRs following ``cr_id``, directly or through a follow-up of one."""
    parent = {c.cr_id: c.follows_id for c in closed}
    out: set[str] = set()
    for cr in parent:
        seen: set[str] = set()
        at = parent.get(cr)
        while at is not None and at not in seen:
            if at == cr_id:
                out.add(cr)
                break
            seen.add(at)
            at = parent.get(at)
    return out


def _baseline(c: ClosedContract, s: _System, refs: list[str]) -> Baseline:
    return Baseline(
        cr=c.cr_id,
        version=c.version,
        system=s.id,
        label=s.label,
        refs=refs,
        closed_at=c.signed_at,
        approved_alone=c.approved_alone,
        title=c.title,
        signed_by=list(c.signer_departments),
    )


def _shared(s: _System, touched: Mapping[str, Collection[str]]) -> list[str]:
    mine = set(touched.get(s.id, ()))
    return sorted(r for r in dict.fromkeys(t.ref for t in s.touched) if r in mine)


def _in_force(start: Key, by: Mapping[Key, ClosedContract]) -> Key:
    """``start``'s system through its lineage: while a close replaced it, the version
    that did."""
    key, seen = start, set[Key]()
    while key in by and key not in seen:
        seen.add(key)
        w = by[key]
        key = (w.cr_id, w.version, key[2])
    return key


def baselines(
    own: CrRow, touched: Mapping[str, Collection[str]], closed: Sequence[ClosedContract]
) -> list[Baseline]:
    """The closed versions ``own`` overlaps, newest first: every one in force whose
    refs on a system meet ``touched`` (system ID to the CR's refs), and on a follow-up,
    each system of the version it follows resolved through that version's lineage
    (``_in_force``), whatever its refs."""
    by = replacers(closed)
    after = _followers(own.id, closed)
    found: dict[Key, Baseline] = {}
    for c in closed:
        if c.cr_id == own.id or c.cr_id in after:
            continue
        for s in changed_systems(c):
            refs = _shared(s, touched)
            if refs and (c.cr_id, c.version, s.id) not in by:
                found[c.cr_id, c.version, s.id] = _baseline(c, s, refs)
    rows = {(c.cr_id, c.version): c for c in closed}
    parent = rows.get((own.follows_id or "", own.follows_version or 0))
    for s in changed_systems(parent) if parent else []:
        assert parent is not None  # noqa: S101 - the loop runs only with one
        key = _in_force((parent.cr_id, parent.version, s.id), by)
        c = rows.get((key[0], key[1]))
        mine = (
            next((x for x in changed_systems(c) if x.id == key[2]), None) if c else None
        )
        if c is not None and mine is not None and key not in found:
            found[key] = _baseline(c, mine, _shared(mine, touched))
    return sorted(found.values(), key=lambda b: (b.closed_at, b.cr), reverse=True)


def read_by(simulation: SimulationRow) -> dict[str, list[str]]:
    """The refs a simulation read, by system: its sources as sent."""
    if simulation.cells is None:
        return {}
    matrix = _Matrix.model_validate(simulation.cells)
    return {s.id: [x.ref for x in s.sources] for s in matrix.systems}


def stale(bundle: _Lineage, simulation: SimulationRow | None) -> list[Baseline]:
    """The baselines the CR overlaps now, on the refs its simulation read, that closed
    after the simulation started and that its snapshot doesn't hold: a contract closed
    (or replaced one, a later close too) since it ran. Approve and the close wait while
    it isn't empty. Empty with no ``ok`` simulation, and once the CR's own version
    closed."""
    cr = bundle.cr
    if simulation is None or simulation.outcome != "ok":
        return []
    if any(c.cr_id == cr.id for c in bundle.closed):
        return []
    held = {b.key for b in stored(simulation.baselines)}
    now = baselines(cr, read_by(simulation), bundle.closed)
    return [b for b in now if b.key not in held and b.closed_at > simulation.started_at]


def replaced_by(
    closed: Sequence[ClosedContract], cr_id: str, version: int
) -> dict[str, ReplacedBy]:
    """Each system of ``cr_id``'s version ``version`` a later close replaced, by the
    first that did."""
    found: dict[str, ReplacedBy] = {}
    for c in closed:
        for b in stored(c.inherits):
            if (b.cr, b.version) == (cr_id, version) and b.system not in found:
                found[b.system] = ReplacedBy(
                    system=b.system, cr=c.cr_id, version=c.version, at=c.signed_at
                )
    return found


def wholly(row: _HasSystems, replaced: Collection[str]) -> bool:
    """Every system the version changed is replaced."""
    mine = {s.id for s in changed_systems(row)}
    return bool(mine) and mine <= set(replaced)


def replacements(row: ContractRow | ClosedContract) -> list[Replacement]:
    """One ``contract_replaced`` per parent version ``row`` (just closed) inherits:
    the systems it replaces and whether anything the parent signed changes."""
    by: dict[tuple[str, int], list[Baseline]] = {}
    for b in stored(row.inherits):
        by.setdefault((b.cr, b.version), []).append(b)
    out: list[Replacement] = []
    for (cr, version), found in by.items():
        labels = ", ".join(b.label or b.system for b in found)
        changed = any(b.changed for b in found)
        tail = "" if changed else "; nothing it signed changes"
        out.append(
            Replacement(
                cr=cr,
                reason=f"{row.cr_id}'s contract v{row.version} replaces {labels}{tail}",
                data={
                    "version": version,
                    "by": {"cr": row.cr_id, "version": row.version},
                    "systems": [b.system for b in found],
                    "changed": changed,
                },
            )
        )
    return out


def cards(found: Sequence[Baseline], closed: Sequence[ClosedContract]) -> list[Card]:
    """One card per baseline version, newest first: its CR, title and close."""
    titles = {(c.cr_id, c.version): c.title for c in closed}
    seen: dict[tuple[str, int], Card] = {}
    for b in found:
        key = (b.cr, b.version)
        if key not in seen:
            seen[key] = Card(
                cr=b.cr,
                version=b.version,
                title=titles.get(key, b.cr),
                closed_at=b.closed_at,
            )
    return list(seen.values())


def stale_text(found: Sequence[Baseline]) -> str:
    """The stale card's words, Approve's 409 and the close's hold: "CR-1042 was
    approved since you simulated; Run again to include its cases"."""
    crs = list(dict.fromkeys(b.cr for b in found))
    if len(crs) == 1:
        return (
            f"{crs[0]} was approved since you simulated; Run again to include its cases"
        )
    named = ", ".join(crs[:-1]) + f" and {crs[-1]}"
    return (
        f"{named} were approved since you simulated; Run again to include their cases"
    )
