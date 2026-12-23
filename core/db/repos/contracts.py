"""PACTIQ's contract versions (ADR 0012 §4, §7): one live version per fingerprint of a
CR (a superseded one doesn't count, so a fingerprint that comes back builds again), built
idempotently, superseded when the fingerprint moves, signed when every signer has.
Writes flush; the caller commits, holding the CR's row lock."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import JsonValue
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import CrTable
from core.db.cr_rows import ClosedContract, ContractRow, FrozenFloor, NewContract
from core.db.rows import ConflictError
from core.db.sim_models import ContractTable

CONFLICTS = frozenset({"pk_contract", "uq_contract_cr_id_fingerprint"})
"""The violations that mean the version exists; any other refusal is re-raised."""


async def create_version(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, new: NewContract
) -> ContractRow:
    """Store the CR's next version, ``in_sign_off``.

    Raises:
        ConflictError: The CR already has a version at this fingerprint that isn't
            superseded (or another writer took the number).
    """
    last = await session.scalar(
        select(func.max(ContractTable.version)).where(ContractTable.cr_id == cr_id)
    )
    row = ContractTable(
        cr_id=cr_id,
        version=(last or 0) + 1,
        org_id=org_id,
        **new.model_dump(),
    )
    try:
        async with session.begin_nested():  # a refused row is expunged with it
            session.add(row)
            await session.flush()
    except IntegrityError as refused:
        diag = getattr(refused.orig, "diag", None)
        if getattr(diag, "constraint_name", None) not in CONFLICTS:
            raise
        msg = f"{cr_id} already has a contract at this fingerprint"
        raise ConflictError(msg) from None
    await session.refresh(row)
    return ContractRow.model_validate(row)


async def current(session: AsyncSession, cr_id: str) -> ContractRow | None:
    """The newest version not superseded, or None."""
    row = await session.scalar(
        select(ContractTable)
        .where(ContractTable.cr_id == cr_id, ContractTable.status != "superseded")
        .order_by(ContractTable.version.desc())
        .limit(1)
    )
    return ContractRow.model_validate(row) if row else None


async def at_fingerprint(
    session: AsyncSession, cr_id: str, fingerprint: str
) -> ContractRow | None:
    """The version built for this fingerprint and not superseded: the build's
    idempotency check."""
    row = await session.scalar(
        select(ContractTable).where(
            ContractTable.cr_id == cr_id,
            ContractTable.fingerprint == fingerprint,
            ContractTable.status != "superseded",
        )
    )
    return ContractRow.model_validate(row) if row else None


async def list_versions(session: AsyncSession, cr_id: str) -> list[ContractRow]:
    """Every version, oldest first: the Contract page's history."""
    rows = await session.scalars(
        select(ContractTable)
        .where(ContractTable.cr_id == cr_id)
        .order_by(ContractTable.version)
    )
    return [ContractRow.model_validate(row) for row in rows]


_CLOSED = (
    ContractTable.cr_id,
    ContractTable.version,
    ContractTable.simulation_id,
    ContractTable.signed_at,
    ContractTable.systems,
    ContractTable.inherits,
    ContractTable.approved_alone,
    ContractTable.signer_departments,
    ContractTable.signer_people,
    CrTable.title,
    CrTable.follows_id,
)


async def closed(session: AsyncSession, project_id: uuid.UUID) -> list[ClosedContract]:
    """The project's closed versions (``signed``, an approved-alone one included),
    oldest close first, with the columns coverage, sign-off and the views read (ADR
    0015 §3): replacement is read from their ``inherits``, so no reverse index.

    Note: one scan of the project's closed versions; a ``contract_ref`` table or a
    GIN index on ``contract.systems`` once a project holds hundreds."""
    rows = await session.execute(
        select(*_CLOSED)
        .join(CrTable, CrTable.id == ContractTable.cr_id)
        .where(CrTable.project_id == project_id, ContractTable.status == "signed")
        .order_by(ContractTable.signed_at, ContractTable.cr_id)
    )
    names = [c.key for c in _CLOSED]
    return [
        ClosedContract.model_validate(dict(zip(names, r, strict=True)))
        for r in rows.all()
    ]


async def version(session: AsyncSession, cr_id: str, number: int) -> ContractRow | None:
    row = await session.get(ContractTable, (cr_id, number))
    return ContractRow.model_validate(row) if row else None


async def supersede(session: AsyncSession, cr_id: str) -> int:
    """Mark every version of the CR not yet superseded as superseded (the fingerprint
    moved); returns how many."""
    result = await session.execute(
        update(ContractTable)
        .where(ContractTable.cr_id == cr_id, ContractTable.status != "superseded")
        .values(status="superseded")
        .returning(ContractTable.version)
    )
    return len(result.all())


async def mark_signed(
    session: AsyncSession, cr_id: str, version: int
) -> ContractRow | None:
    """Sign a version still ``in_sign_off``; None when it isn't (already signed,
    superseded or missing), so a second close changes nothing."""
    row = await session.scalar(
        update(ContractTable)
        .where(
            ContractTable.cr_id == cr_id,
            ContractTable.version == version,
            ContractTable.status == "in_sign_off",
        )
        .values(status="signed", signed_at=datetime.now(UTC))
        .returning(ContractTable)
    )
    if row is None:
        return None
    return ContractRow.model_validate(row)


async def set_conformance(
    session: AsyncSession,
    cr_id: str,
    version: int,
    conformance: dict[str, JsonValue],
) -> ContractRow:
    """Store a version's conformance cells, stamped now: frozen at close, and again on
    each Run checks (ADR 0012 §6).

    Raises:
        KeyError: no such version.
    """
    row = await session.scalar(
        update(ContractTable)
        .where(ContractTable.cr_id == cr_id, ContractTable.version == version)
        .values(conformance=conformance, conformance_at=datetime.now(UTC))
        .returning(ContractTable)
    )
    if row is None:
        raise KeyError(f"{cr_id} v{version}")
    return ContractRow.model_validate(row)


async def freeze_signers(  # noqa: PLR0913 - ADR 0014 §4's four frozen fields
    session: AsyncSession,
    cr_id: str,
    version: int,
    *,
    departments: Sequence[uuid.UUID],
    people: Sequence[uuid.UUID],
    approved_alone_level: str | None,
    unmatched_floors: Sequence[FrozenFloor],
) -> ContractRow:
    """Store a version's signer set, the level it closes alone at (``None``: it has
    signers) and its unmatched floors, as the build saw them (ADR 0014 §4).

    Raises:
        KeyError: no such version.
    """
    row = await session.scalar(
        update(ContractTable)
        .where(ContractTable.cr_id == cr_id, ContractTable.version == version)
        .values(
            signer_departments=list(departments),
            signer_people=list(people),
            approved_alone=approved_alone_level is not None,
            approved_alone_level=approved_alone_level,
            unmatched_floors=[f.model_dump() for f in unmatched_floors],
        )
        .returning(ContractTable)
    )
    if row is None:
        raise KeyError(f"{cr_id} v{version}")
    await session.refresh(row)
    return ContractRow.model_validate(row)
