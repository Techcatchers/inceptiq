"""The business profile: the org, its people and its projects (ADR 0002 §2).

Writes flush; the caller commits, so a route's writes land together or not at all.
Every lookup and list is filtered by ``org_id``, although a deployment has one org.
"""

import re
import unicodedata
import uuid
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime, timedelta

from pydantic import JsonValue
from sqlalchemy import Text, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import OrgTable, PersonTable, ProjectTable
from core.db.repos.logins import display_name_for
from core.db.rows import ConflictError, Org, Person, Project, ProjectOwner, Role

NAME_INDEX = "uq_project_org_id_name"
SLUG_BASE_MAX = 56
SEEN_EVERY = timedelta(minutes=5)
"""How stale ``last_seen_at`` may get before a status call writes it again."""


def _org(row: OrgTable) -> Org:
    return Org(
        id=row.id,
        slug=row.slug,
        name=row.name,
        has_logo=row.logo is not None,
    )


async def _flush_unique(session: AsyncSession, what: str) -> None:
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        msg = f"{what} is already taken"
        raise ConflictError(msg) from None


async def _org_row(session: AsyncSession) -> OrgTable | None:
    return await session.scalar(select(OrgTable))


async def get_org(session: AsyncSession) -> Org | None:
    """The deployment's org, or ``None`` until it is created."""
    row = await _org_row(session)
    return _org(row) if row else None


async def put_org(session: AsyncSession, *, slug: str, name: str) -> tuple[Org, bool]:
    """Create the org on the first call, update it after. Returns it and whether it
    was created.

    Raises:
        ConflictError: Another request created the org first (the unique index on
            ``(true)`` refused this one).
    """
    row = await _org_row(session)
    created = row is None
    if row is None:
        row = OrgTable(slug=slug, name=name)
        session.add(row)
    else:
        row.slug, row.name = slug, name
    await _flush_unique(session, "the org")
    return _org(row), created


async def get_logo(session: AsyncSession) -> tuple[bytes, str] | None:
    """The logo and its media type, if the org has one."""
    row = await _org_row(session)
    if row is None or row.logo is None or row.logo_media_type is None:
        return None
    return row.logo, row.logo_media_type


async def put_logo(session: AsyncSession, content: bytes, media_type: str) -> bool:
    """Store the logo. ``False`` when there is no org yet."""
    row = await _org_row(session)
    if row is None:
        return False
    row.logo, row.logo_media_type = content, media_type
    await session.flush()
    return True


def _unchanged(row: PersonTable, app_role: Role, *, seen: bool, now: datetime) -> bool:
    """Nothing to write: the role still matches, and a sighting is recent enough."""
    if row.app_role != app_role:
        return False
    return not seen or (
        row.last_seen_at is not None and now - row.last_seen_at < SEEN_EVERY
    )


async def ensure_person(
    session: AsyncSession, *, login: str, app_role: Role, seen: bool
) -> Person | None:
    """Upsert a login as a person; ``None`` when there is no org yet.

    The login matches in any case, so the first sign-in finds a person the business
    added as a business user (ADR 0014 §1). ``app_role`` always mirrors auth; ``seen``
    stamps ``last_seen_at``.
    """
    org = await _org_row(session)
    if org is None:
        return None
    now = datetime.now(UTC)
    existing = await session.scalar(
        select(PersonTable).where(
            PersonTable.org_id == org.id,
            func.lower(PersonTable.login) == login.lower(),
        )
    )
    # Note: one read per status call, and a write at most every SEEN_EVERY; cache
    # recent logins in-process if status traffic still shows up in the database.
    if existing is not None and _unchanged(existing, app_role, seen=seen, now=now):
        return Person.model_validate(existing)
    seen_at = now if seen else None
    changes = {"app_role": app_role} | ({"last_seen_at": seen_at} if seen else {})
    if existing is not None:
        for field, value in changes.items():
            setattr(existing, field, value)
        await session.flush()
        return Person.model_validate(existing)
    statement = (
        insert(PersonTable)
        .values(
            id=uuid.uuid7(),
            org_id=org.id,
            login=login,
            display_name=display_name_for(login),
            app_role=app_role,
            last_seen_at=seen_at,
        )
        .on_conflict_do_update(
            index_elements=[PersonTable.org_id, func.lower(PersonTable.login)],
            set_=changes,
        )
        .returning(PersonTable)
    )
    row = await session.scalar(statement, execution_options={"populate_existing": True})
    return Person.model_validate(row)


async def list_people(session: AsyncSession, org_id: uuid.UUID) -> list[Person]:
    rows = await session.scalars(
        select(PersonTable)
        .where(PersonTable.org_id == org_id)
        .order_by(PersonTable.login)
    )
    return [Person.model_validate(row) for row in rows]


async def patch_person(
    session: AsyncSession,
    org_id: uuid.UUID,
    person_id: uuid.UUID,
    changes: Mapping[str, JsonValue],
) -> Person | None:
    """Apply the given profile fields; ``None`` when the person doesn't exist.
    ``identities`` merges per key in one statement (``||``, then ``-`` for the keys
    given ``None``), so two admins mapping different systems don't overwrite each
    other."""
    row = await session.scalar(
        select(PersonTable).where(
            PersonTable.org_id == org_id, PersonTable.id == person_id
        )
    )
    if row is None:
        return None
    for field, value in changes.items():
        if field != "identities":
            setattr(row, field, value)
    await session.flush()
    identities = changes.get("identities")
    if isinstance(identities, dict):
        sets = {k: v for k, v in identities.items() if v is not None}
        drop = [k for k, v in identities.items() if v is None]
        merged = PersonTable.identities.op("||")(cast(sets, JSONB)).op("-")(
            cast(drop, ARRAY(Text))
        )
        await session.execute(
            update(PersonTable)
            .where(PersonTable.id == row.id)
            .values(identities=merged)
            .execution_options(synchronize_session=False)
        )
        await session.refresh(row)
    return Person.model_validate(row)


async def _projects(
    session: AsyncSession, rows: Sequence[ProjectTable]
) -> list[Project]:
    """The rows as ``Project``s, each with its owner (one read for all)."""
    ids = {row.created_by for row in rows if row.created_by}
    owners: dict[uuid.UUID, ProjectOwner] = {}
    if ids:
        people = await session.scalars(
            select(PersonTable).where(PersonTable.id.in_(ids))
        )
        owners = {p.id: ProjectOwner.model_validate(p) for p in people}
    return [
        Project.model_validate(row).model_copy(
            update={"owner": owners.get(row.created_by) if row.created_by else None}
        )
        for row in rows
    ]


async def list_projects(session: AsyncSession, org_id: uuid.UUID) -> list[Project]:
    rows = await session.scalars(
        select(ProjectTable)
        .where(ProjectTable.org_id == org_id)
        .order_by(ProjectTable.slug)
    )
    return await _projects(session, list(rows))


async def _project_row(
    session: AsyncSession, org_id: uuid.UUID, project_id: uuid.UUID
) -> ProjectTable | None:
    return await session.scalar(
        select(ProjectTable).where(
            ProjectTable.org_id == org_id, ProjectTable.id == project_id
        )
    )


async def get_project(
    session: AsyncSession, org_id: uuid.UUID, project_id: uuid.UUID
) -> Project | None:
    row = await _project_row(session, org_id, project_id)
    return (await _projects(session, [row]))[0] if row else None


def slug_for(name: str) -> str:
    """ADR 0014 §1: lowercase ASCII (accents dropped by NFKD), each run of anything
    else one ``-``, trimmed of ``-``; ``project`` when nothing is left. Capped so a
    ``-<n>`` suffix still fits the old 63-character slugs."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:SLUG_BASE_MAX].rstrip("-") or "project"


def next_slug(base: str, taken: Collection[str]) -> str:
    """``base``, else the first free ``base-2``, ``base-3``…"""
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


async def _taken(session: AsyncSession, org_id: uuid.UUID, base: str) -> set[str]:
    rows = await session.scalars(
        select(ProjectTable.slug).where(
            ProjectTable.org_id == org_id,
            or_(ProjectTable.slug == base, ProjectTable.slug.startswith(f"{base}-")),
        )
    )
    return set(rows)


def _refused(refused: IntegrityError) -> str | None:
    diag = getattr(refused.orig, "diag", None)
    return getattr(diag, "constraint_name", None)


def _name_taken(name: str) -> ConflictError:
    return ConflictError(f"There's already a project called {name}")


async def create_project(
    session: AsyncSession, *, name: str, created_by: uuid.UUID | None = None
) -> Project:
    """Make the slug from ``name`` (ADR 0014 §1); a lost race for it retries once with
    the next number. ``created_by`` is its owner.

    Raises:
        ConflictError: There's no org yet, or the org has a project of this name.
    """
    org = await _org_row(session)
    if org is None:
        msg = "create the org first"
        raise ConflictError(msg)
    base = slug_for(name)
    for _attempt in range(2):
        slug = next_slug(base, await _taken(session, org.id, base))
        row = ProjectTable(org_id=org.id, slug=slug, name=name, created_by=created_by)
        try:
            async with session.begin_nested():  # a refused row is expunged with it
                session.add(row)
                await session.flush()
        except IntegrityError as refused:
            if _refused(refused) == NAME_INDEX:
                raise _name_taken(name) from None
            continue  # the slug was just taken
        return (await _projects(session, [row]))[0]
    msg = f"no free slug for {base!r}"
    raise ConflictError(msg)


async def patch_project(
    session: AsyncSession, org_id: uuid.UUID, project_id: uuid.UUID, *, name: str
) -> Project | None:
    """Rename; the slug never changes. ``None`` when there's no such project.

    Raises:
        ConflictError: The org has another project of this name.
    """
    row = await _project_row(session, org_id, project_id)
    if row is None:
        return None
    try:
        async with session.begin_nested():
            row.name = name
            await session.flush()
    except IntegrityError:
        raise _name_taken(name) from None
    return (await _projects(session, [row]))[0]


async def org_settings(
    session: AsyncSession, org_id: uuid.UUID
) -> dict[str, JsonValue]:
    """``org.settings``: authority roles and risk thresholds (ADR 0004)."""
    row = await session.get(OrgTable, org_id)
    return dict(row.settings) if row else {}


async def merge_org_settings(
    session: AsyncSession, org_id: uuid.UUID, values: Mapping[str, JsonValue]
) -> None:
    """Set top-level keys of ``org.settings``, keeping the others."""
    row = await session.get(OrgTable, org_id)
    if row is not None:
        row.settings = {**row.settings, **values}
        await session.flush()


async def project_settings(
    session: AsyncSession, project_id: uuid.UUID
) -> dict[str, JsonValue]:
    """``project.settings``: the glossary LOGIQ's Clarifier reads (one project's words,
    never another's)."""
    row = await session.get(ProjectTable, project_id)
    return dict(row.settings) if row else {}


async def merge_project_settings(
    session: AsyncSession, project_id: uuid.UUID, values: Mapping[str, JsonValue]
) -> None:
    """Set top-level keys of ``project.settings``, keeping the others."""
    row = await session.get(ProjectTable, project_id)
    if row is not None:
        row.settings = {**row.settings, **values}
        await session.flush()
