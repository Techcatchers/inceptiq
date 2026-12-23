"""Simulate's and the Contract page's views (ADR 0012 §9): rows to read models. Pure:
the routes load the rows. Every figure is a stored sandbox output or a count code
makes here (the agreement share); nothing is computed by a model."""

import uuid
from collections.abc import Collection, Mapping, Sequence

from pydantic import AwareDatetime, TypeAdapter

from core.agents.protolab.schemas import (
    Param,
)
from core.cr import (
    conformance,
    coverage,
    flow_path,
    lineage_schemas,
    pick_view,
    signed_view,
    signoff,
)
from core.cr.bundle import Bundle, department_ref, ref
from core.cr.contract import SIGNING
from core.cr.contract_build import contract_risk
from core.cr.contract_schemas import (
    Behaviour,
    Conformance,
    ContractDraft,
    ContractOut,
    ContractStatus,
    ContractSystemOut,
    DecisionCapture,
    ProposedPin,
    Rederiving,
    SignAs,
    Signer,
    StoredConformance,
    TouchedSystem,
    Untouched,
    VersionOut,
    VersionReason,
    WaitingOn,
)
from core.cr.contract_sign import open_to, signers_for, signing
from core.cr.contract_signers import ChangedCase
from core.cr.department_cards import frozen_floors
from core.cr.inherit_schemas import (
    InheritedLeftOut,
    InheritedScenario,
    InheritsOut,
    ReplacedByOut,
)
from core.cr.schemas import PersonRef, Unapproved
from core.db.cr_rows import ContractRow, EventRow, SimulationRow

_PARAMS = TypeAdapter(list[Param])
_DECISIONS = TypeAdapter(list[DecisionCapture])
_SYSTEMS = TypeAdapter(list[TouchedSystem])
_UNTOUCHED = TypeAdapter(list[Untouched])
_DRAFTS = TypeAdapter(list[ContractDraft])
_PINS = TypeAdapter(list[ProposedPin])
SUPERSEDED = "contract_superseded"
_STATUS = TypeAdapter(ContractStatus)


def _captured(row: ContractRow) -> dict[str, DecisionCapture]:
    return {d.label: d for d in _DECISIONS.validate_python(row.decisions)}


def _kept(row: ContractRow) -> set[str]:
    return {o.scenario for o in Behaviour.model_validate(row.behaviour).outcomes}


def _superseded(events: Sequence[EventRow]) -> dict[int, AwareDatetime]:
    """Each version's ``contract_superseded`` time (``data: {version}``)."""
    return {
        v: e.at
        for e in events
        if e.type == SUPERSEDED and isinstance(v := e.data.get("version"), int)
    }


def _reason(
    v: ContractRow, before: ContractRow | None, names: Mapping[uuid.UUID, str]
) -> VersionReason:
    if before is None:
        return VersionReason(added=[], removed=[], decisions=[], by=None)
    now, then = _captured(v), _captured(before)
    moved = [k for k, d in now.items() if k not in then or then[k].value != d.value]
    deciders = {now[k].decided_by for k in moved}
    one = next(iter(deciders)) if len(deciders) == 1 else None
    return VersionReason(
        added=sorted(_kept(v) - _kept(before)),
        removed=sorted(_kept(before) - _kept(v)),
        decisions=sorted({*moved, *(k for k in then if k not in now)}),
        by=PersonRef(id=one, display_name=names[one])
        if one is not None and one in names
        else None,
    )


def history(
    versions: Sequence[ContractRow],
    events: Sequence[EventRow] = (),
    names: Mapping[uuid.UUID, str] | None = None,
) -> list[VersionOut]:
    """Each version with the decision labels new or changed since the one before,
    those that left force, why it was built and when it was superseded."""
    out: list[VersionOut] = []
    superseded = _superseded(events)
    before: ContractRow | None = None
    for v in versions:
        now = {k: d.value for k, d in _captured(v).items()}
        then = {k: d.value for k, d in _captured(before).items()} if before else {}
        out.append(
            VersionOut(
                version=v.version,
                fingerprint=v.fingerprint,
                status=_STATUS.validate_python(v.status),
                created_at=v.created_at,
                changed=[k for k, value in now.items() if then.get(k) != value]
                if before
                else [],
                removed=[label for label in then if label not in now],
                reason=_reason(v, before, names or {}),
                superseded_at=superseded.get(v.version),
            )
        )
        before = v
    return out


type _Why = tuple[str, list[ChangedCase]]


def _why(bundle: Bundle, row: ContractRow) -> dict[uuid.UUID, _Why]:
    """Each changed baseline's signer the CR's own set doesn't hold, with why they
    sign, by this contract's cases (ADR 0015 §5, design decision 7): "Signed CR-1042's
    contract v2, which changes on I-03 and I-05", and each case's scenario there."""
    inherits = coverage.stored(row.inherits)
    if not inherits:
        return {}
    mine = signoff.signer_set(bundle, contract_risk(bundle, len(row.systems)))
    own = {*mine.departments, *mine.people}
    out: dict[uuid.UUID, _Why] = {}
    for parent in signoff.parents(bundle, inherits):
        cases = {
            c.id: c.signed_id
            for b in inherits
            if (b.cr, b.version) == (parent.cr_id, parent.version)
            for c in b.scenarios
            if c.result == "changed"
        }
        on = sorted(cases)
        named = ", ".join(on[:-1]) + f" and {on[-1]}" if len(on) > 1 else on[0]
        why = (
            f"Signed {parent.cr_id}'s contract v{parent.version}, which changes on "
            f"{named}"
        )
        changed = [ChangedCase(id=c, was=cases[c]) for c in on]
        for x in (*parent.signer_departments, *parent.signer_people):
            if x not in own:
                out.setdefault(x, (why, changed))
    return out


def _signer(
    why: Mapping[uuid.UUID, _Why], who: uuid.UUID
) -> dict[str, str | list[ChangedCase] | None]:
    found = why.get(who)
    return {"reason": found[0], "changed": found[1]} if found else {"reason": None}


def _signers(bundle: Bundle, row: ContractRow) -> list[Signer]:
    """The frozen set as stored, never recomputed: the departments, then the tagged
    people, each one who left the project marked lapsed, and a changed baseline's
    signers with why."""
    why = _why(bundle, row)
    departments = [
        Signer.model_validate(
            {"department": department_ref(bundle, d), "person": None, **_signer(why, d)}
        )
        for d in row.signer_departments
    ]
    return departments + [
        Signer.model_validate(
            {
                "department": None,
                "person": ref(bundle, p),
                "lapsed": not ((m := bundle.people.get(p)) and m.departments),
                **_signer(why, p),
            }
        )
        for p in row.signer_people
    ]


def _inherits(row: ContractRow) -> list[InheritsOut]:
    return [
        InheritsOut(
            cr=b.cr,
            version=b.version,
            system=b.system,
            label=b.label or b.system,
            approved_alone=b.approved_alone,
            title=b.title or b.cr,
            closed_at=b.closed_at,
            scenarios=[
                InheritedScenario(
                    id=c.id,
                    signed_id=c.signed_id,
                    title=c.title,
                    expected=c.expected,
                    result=c.result,
                    explained_by=c.explained_by,
                )
                for c in b.scenarios
            ],
            left_out=[
                InheritedLeftOut(
                    cr=b.cr,
                    version=b.version,
                    title=b.title or b.cr,
                    signed_id=x.signed_id,
                    reason=x.reason,
                )
                for x in b.left_out
            ],
        )
        for b in coverage.stored(row.inherits)
    ]


def waiting_on(
    bundle: Bundle, row: ContractRow, unapproved: Sequence[Unapproved]
) -> list[WaitingOn]:
    """ADR 0015 §3's hold first (a contract closed since this CR simulated: its owner
    runs PROTOLAB again, ``coverage.stale_text``), then the signer departments with no
    signature, the signer people unsigned, then the stated rules still waiting on their
    department."""
    if row.status != SIGNING:
        return []
    label = f"v{row.version}"
    departments, people = signoff.waiting(bundle, row)
    held = signed_view.stale(bundle)
    owner = ref(bundle, bundle.cr.owner_id)
    return (
        [
            WaitingOn(  # the hold: neither a department nor a person signs it
                label=coverage.stale_text(held),
                department=None,
                person=None,
                people=[owner] if owner else [],
            )
        ]
        if held
        else []
    ) + (
        [
            WaitingOn(
                label=label,
                department=department_ref(bundle, d),
                person=None,
                people=signers_for(bundle, d),
            )
            for d in departments
        ]
        + [
            WaitingOn(label=label, department=None, person=who, people=[who])
            for p in people
            if (who := ref(bundle, p))
        ]
        + [
            WaitingOn(
                label=u.label, department=u.department, person=None, people=u.asked
            )
            for u in unapproved
        ]
    )


def _can_sign(bundle: Bundle, caller: uuid.UUID | None) -> SignAs | None:
    """What the caller may sign, only where ``sign`` would take it (``signing``)."""
    if caller is None or signing(bundle) is None:
        return None
    departments, own = open_to(bundle, caller)
    named = [n for d in departments if (n := department_ref(bundle, d))]
    return SignAs(departments=named, as_person=own) if named or own else None


def _source(pinned: str, commit: str | None) -> str:
    """``code@<sha>`` or ``formulas@<revision>``, at the commit act 6 last read."""
    return pinned if commit is None else f"{pinned.partition('@')[0]}@{commit}"


def contract_out(  # noqa: PLR0913 - the view's inputs, by name
    simulation: SimulationRow,
    versions: Sequence[ContractRow],
    bundle: Bundle,
    *,
    unapproved: Sequence[Unapproved] = (),
    caller: uuid.UUID | None = None,
    rederiving: Collection[Rederiving] = (),
    links: Collection[flow_path.Link] = (),
) -> ContractOut:
    """``simulation`` is the one the contract pins. ``versions`` are every version of
    the CR, oldest first; ``bundle`` the CR's, whose current version is shown;
    ``unapproved`` the stated rules still waiting on their department
    (``ratify.unapproved``); ``caller`` whose ``can_sign`` it is; ``rederiving`` the
    systems act 6 is re-deriving now; ``links`` the index's edges among the pinned
    simulation's slices (``flow_links``). The signers, ``approved_alone`` and the
    unmatched floors are the row's, frozen at build. Conformance is the frozen one,
    else computed now from the pinned run; a system act 6 re-derived shows the commit
    it read in ``source``.

    Raises:
        LookupError: the bundle holds no contract version.
    """
    row = bundle.contract
    if row is None:
        msg = "No contract yet"
        raise LookupError(msg)
    names = {p.id: p.display_name for p in bundle.people.values()}
    behaviour = Behaviour.model_validate(row.behaviour)
    checked = (
        StoredConformance.model_validate(row.conformance) if row.conformance else None
    )
    ran = conformance.pinned(simulation)
    if checked is None and not isinstance(ran, str):
        checked = conformance.cells(behaviour, ran)
    gone = coverage.replaced_by(bundle.closed, row.cr_id, row.version)
    if checked is not None:  # a version frozen before its replacement reads it now
        checked = conformance.replaced(checked, gone)
    stale = signed_view.stale(bundle, simulation) if row.status == SIGNING else []
    shown = (
        None
        if checked is None
        else Conformance(
            **checked.model_dump(),
            rederiving=sorted(rederiving, key=lambda r: r.system),
        )
    )
    read = {r.system: r.commit for r in checked.rederived} if checked else {}
    return ContractOut(
        cr_id=row.cr_id,
        version=row.version,
        fingerprint=row.fingerprint,
        status=_STATUS.validate_python(row.status),
        simulation_id=row.simulation_id,
        code_hash=row.code_hash,
        statement=behaviour.statement,
        outcomes=behaviour.outcomes,
        outputs=behaviour.outputs,
        excluded=behaviour.excluded,
        params=_PARAMS.validate_python(row.params),
        decisions=_DECISIONS.validate_python(row.decisions),
        systems=[
            ContractSystemOut(
                **s.model_dump(exclude={"source"}),
                source=_source(s.source, read.get(s.id)),
                conformance=conformance.count(
                    checked or StoredConformance(cells=[]), s.id
                ),
            )
            for s in _SYSTEMS.validate_python(row.systems)
        ],
        untouched=_UNTOUCHED.validate_python(row.untouched),
        drafts=_DRAFTS.validate_python(row.drafts),
        proposed=_PINS.validate_python(row.proposed),
        signers=_signers(bundle, row),
        approved_alone=row.approved_alone,
        unmatched_floors=frozen_floors(row),
        signatures=signoff.signatures(bundle.events, row),
        waiting_on=waiting_on(bundle, row, unapproved),
        can_sign=_can_sign(bundle, caller),
        history=history(versions, bundle.events, names),
        conformance=shown,
        conformance_at=row.conformance_at,
        created_at=row.created_at,
        signed_at=row.signed_at,
        flow=None if isinstance(ran, str) else flow_path.flow_of(ran, links),
        picks=pick_view.contract_picks(
            simulation,
            {q.id: q for q in bundle.questions},
            pick_view.answered(bundle),
        ),
        runs=pick_view.contract_runs(simulation),
        inherits=_inherits(row),
        replaced_by=[ReplacedByOut(**r.model_dump()) for r in gone.values()],
        stale_baselines=[
            lineage_schemas.Baseline(**c.model_dump())
            for c in coverage.cards(stale, bundle.closed)
        ],
    )
