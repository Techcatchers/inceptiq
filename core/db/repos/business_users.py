"""A project's business users (ADR 0014 §1, §6): people, by login, in one or more of
the org's departments, signing off for each or not. Writes flush; the caller commits.

Adding a login nobody has signed in with creates its person (``app_role`` null), so
routing and the inbox stay keyed on person IDs; the first sign-in finds that row.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import PersonTable
from core.db.people_models import (
    BusinessUserDepartmentTable,
    BusinessUserTable,
    DepartmentTable,
)
from core.db.people_rows import BusinessUser, Department, Membership
from core.db.repos.logins import as_login, display_name_for
from core.db.rows import ConflictError, Member, Person

type Pick = tuple[uuid.UUID, bool]
"""A department and whether the person signs off for it."""


class UnknownDepartmentError(LookupError):
    """A department ID that isn't one of the org's."""


async def _memberships(
    session: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[Membership]]:
    rows = await session.execute(
        select(BusinessUserDepartmentTable, DepartmentTable)
        .join(DepartmentTable)
        .where(BusinessUserDepartmentTable.business_user_id.in_(ids))
        .order_by(func.lower(DepartmentTable.name))
    )
    out: dict[uuid.UUID, list[Membership]] = {i: [] for i in ids}
    for link, department in rows:
        out[link.business_user_id].append(
            Membership(
                department=Department.model_validate(department),
                signs_off=link.signs_off,
            )
        )
    return out


async def list_business_users(
    session: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> list[BusinessUser]:
    """The project's business users by login, or just ``user_id``."""
    query = (
        select(BusinessUserTable, PersonTable)
        .join(PersonTable, PersonTable.id == BusinessUserTable.person_id)
        .where(BusinessUserTable.project_id == project_id)
        .order_by(func.lower(PersonTable.login))
    )
    if user_id is not None:
        query = query.where(BusinessUserTable.id == user_id)
    pairs = (await session.execute(query)).all()
    links = await _memberships(session, [user.id for user, _ in pairs])
    return [
        BusinessUser(
            id=user.id,
            project_id=user.project_id,
            person_id=person.id,
            display_name=person.display_name,
            login=person.login,
            app_role=person.app_role,  # pyright: ignore[reportArgumentType] - the check constraint holds it
            last_seen_at=person.last_seen_at,
            departments=links[user.id],
        )
        for user, person in pairs
    ]


async def _check(
    session: AsyncSession, org_id: uuid.UUID, picks: Sequence[Pick]
) -> None:
    ids = {department for department, _ in picks}
    found = set(
        await session.scalars(
            select(DepartmentTable.id).where(
                DepartmentTable.org_id == org_id, DepartmentTable.id.in_(ids)
            )
        )
    )
    if unknown := ids - found:
        msg = f"not one of the org's departments: {sorted(map(str, unknown))}"
        raise UnknownDepartmentError(msg)


async def _person(session: AsyncSession, org_id: uuid.UUID, handle: str) -> uuid.UUID:
    """The person with this login in any case, created when nobody has it."""
    login = as_login(handle)
    added = await session.scalar(
        insert(PersonTable)
        .values(
            id=uuid.uuid7(),
            org_id=org_id,
            login=login,
            display_name=display_name_for(login),
        )
        .on_conflict_do_nothing(
            index_elements=[PersonTable.org_id, func.lower(PersonTable.login)]
        )
        .returning(PersonTable.id)
    )
    if added is not None:
        return added
    found = await session.execute(
        select(PersonTable.id).where(
            PersonTable.org_id == org_id,
            func.lower(PersonTable.login) == login.lower(),
        )
    )
    return found.scalar_one()


async def _link(
    session: AsyncSession, user_id: uuid.UUID, picks: Sequence[Pick]
) -> None:
    session.add_all(
        BusinessUserDepartmentTable(
            business_user_id=user_id, department_id=department, signs_off=signs
        )
        for department, signs in dict(picks).items()
    )
    await session.flush()


async def add_business_user(
    session: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    handle: str,
    picks: Sequence[Pick],
    added_by: str,
) -> BusinessUser:
    """Raises ``UnknownDepartmentError`` for a department outside the org and
    ``ConflictError`` when the person is already in the project."""
    await _check(session, org_id, picks)
    person_id = await _person(session, org_id, handle)
    row = BusinessUserTable(
        org_id=org_id, project_id=project_id, person_id=person_id, added_by=added_by
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError:
        msg = "already a business user of this project"
        raise ConflictError(msg) from None
    await _link(session, row.id, picks)
    (user,) = await list_business_users(session, project_id, row.id)
    return user


async def set_departments(
    session: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    picks: Sequence[Pick],
) -> BusinessUser | None:
    """Replace their departments; ``None`` when they aren't the project's."""
    await _check(session, org_id, picks)
    if not await list_business_users(session, project_id, user_id):
        return None
    await session.execute(
        delete(BusinessUserDepartmentTable).where(
            BusinessUserDepartmentTable.business_user_id == user_id
        )
    )
    await _link(session, user_id, picks)
    (user,) = await list_business_users(session, project_id, user_id)
    return user


async def remove_business_user(
    session: AsyncSession, project_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """Their stored routing stands (ADR 0010 §1); their person stays."""
    gone = await session.execute(
        delete(BusinessUserTable)
        .where(
            BusinessUserTable.project_id == project_id,
            BusinessUserTable.id == user_id,
        )
        .returning(BusinessUserTable.id)
    )
    return gone.first() is not None


async def list_members(
    session: AsyncSession, org_id: uuid.UUID, project_id: uuid.UUID
) -> list[Member]:
    """Every person of the org, with their departments in ``project_id`` and those they
    sign off for there."""
    people = await session.scalars(
        select(PersonTable)
        .where(PersonTable.org_id == org_id)
        .order_by(PersonTable.login)
    )
    links = await session.execute(
        select(
            BusinessUserTable.person_id,
            DepartmentTable.id,
            DepartmentTable.name,
            BusinessUserDepartmentTable.signs_off,
        )
        .select_from(BusinessUserTable)
        .join(
            BusinessUserDepartmentTable,
            BusinessUserDepartmentTable.business_user_id == BusinessUserTable.id,
        )
        .join(
            DepartmentTable,
            DepartmentTable.id == BusinessUserDepartmentTable.department_id,
        )
        .where(BusinessUserTable.project_id == project_id)
        .order_by(func.lower(DepartmentTable.name))
    )
    held: dict[uuid.UUID, list[tuple[uuid.UUID, str, bool]]] = {}
    for person_id, department_id, name, signs in links:
        held.setdefault(person_id, []).append((department_id, name, signs))
    return [
        Member(
            **Person.model_validate(p).model_dump(),
            departments=[d for d, _, _ in held.get(p.id, [])],
            signs_off=[d for d, _, signs in held.get(p.id, []) if signs],
        )
        for p in people
    ]


async def member(
    session: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    person_id: uuid.UUID,
) -> Member:
    """One person of the org as ``list_members`` reads them (stopgap, as there)."""
    return next(
        p for p in await list_members(session, org_id, project_id) if p.id == person_id
    )
