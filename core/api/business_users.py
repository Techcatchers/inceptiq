"""The org's departments and each project's business users (ADR 0014 §1, §6), on the
Business profile. Reads are open to any signed-in user (the pickers read them); every
write is admin only. Plain CRUD, so the routes call the repositories directly.

Logs carry IDs and counts only: never a login, an email or a name (ADR 0014 §7).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from core.api.auth.deps import CurrentAuth, require_admin
from core.api.deps import LOCAL_LOGIN, CurrentOrg, CurrentProject, DbSession
from core.api.problems import INVALID, Problem, documented, problem
from core.cr import areas, loop
from core.cr.schemas import PersonRef
from core.db import ConflictError
from core.db.people_rows import BusinessUser, Department
from core.db.repos import business_users as users
from core.db.repos import departments
from core.db.rows import Role
from core.logging import get_logger

Admin = [Depends(require_admin)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Login = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=320,
        pattern=r"^[^\s@]+(@[^\s@]+)?$",
    ),
]
"""A handle or an email: no spaces, at most one ``@``."""
RESERVED = frozenset({"none", "ambiguous"})
"""The Matcher's two verdicts (``core.agents.logiq.matcher``): a department named one
would read as no match."""
MAX_DEPARTMENTS = 50

log = get_logger("core.api.business_users")
router = APIRouter(prefix="/api", tags=["profile"], responses=INVALID)
# Each business-user write is followed, after its commit, by ``areas.resolve`` (as
# Approve does): a change to the project's departments re-picks the floors' areas, so
# Finance keeps the expense card (``expense.visible_to``) and floors their signers.


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DepartmentIn(Body):
    name: Name

    @field_validator("name")
    @classmethod
    def _not_a_verdict(cls, name: str) -> str:
        if name.casefold() in RESERVED:
            msg = f"{name} is reserved: pick another name"
            raise ValueError(msg)
        return name


class DepartmentOut(Body):
    id: uuid.UUID
    name: str


class DepartmentTaken(Problem):
    """409 for a department name the org has, in any case: its ``department_id``."""

    department_id: uuid.UUID


class Pick(Body):
    department_id: uuid.UUID
    signs_off: bool = False


Picks = Annotated[list[Pick], Field(min_length=1, max_length=MAX_DEPARTMENTS)]


class BusinessUserIn(Body):
    login: Login
    """A username or an email: the person's login, matched in any case."""
    departments: Picks


class BusinessUserPatch(Body):
    departments: Picks


class MembershipOut(Body):
    department: DepartmentOut
    signs_off: bool


class BusinessUserOut(Body):
    id: uuid.UUID
    person: PersonRef
    login: str
    app_role: Role | None
    """For information only: null means "Not signed in yet"; it comes from auth."""
    last_seen_at: AwareDatetime | None
    departments: list[MembershipOut]


def _department(row: Department) -> DepartmentOut:
    return DepartmentOut(id=row.id, name=row.name)


def _user(row: BusinessUser) -> BusinessUserOut:
    return BusinessUserOut(
        id=row.id,
        person=PersonRef(id=row.person_id, display_name=row.display_name),
        login=row.login,
        app_role=row.app_role,
        last_seen_at=row.last_seen_at,
        departments=[
            MembershipOut(department=_department(m.department), signs_off=m.signs_off)
            for m in row.departments
        ],
    )


def _picks(picks: list[Pick]) -> list[tuple[uuid.UUID, bool]]:
    return [(p.department_id, p.signs_off) for p in picks]


def _counts(row: BusinessUser) -> dict[str, int]:
    signing = sum(m.signs_off for m in row.departments)
    return {"departments": len(row.departments), "signs_off": signing}


@router.get("/departments", operation_id="departments_list")
async def list_departments(org: CurrentOrg, session: DbSession) -> list[DepartmentOut]:
    return [_department(d) for d in await departments.list_departments(session, org.id)]


@router.post(
    "/departments",
    operation_id="department_create",
    status_code=201,
    dependencies=Admin,
    response_model=DepartmentOut,
    responses={409: {"model": DepartmentTaken, "description": "Conflict"}},
)
async def create_department(
    body: DepartmentIn, request: Request, org: CurrentOrg, session: DbSession
) -> DepartmentOut | JSONResponse:
    """409 when the org has a department of this name in any case, with its ID."""
    row, created = await departments.create_department(session, org.id, body.name)
    if not created:
        detail = f"There's already a department called {row.name}"
        return problem(request, 409, detail, extra={"department_id": str(row.id)})
    await session.commit()
    log.info("department.created", outcome="ok", attrs={"department_id": str(row.id)})
    return _department(row)


@router.get(
    "/projects/{project_id}/business-users",
    operation_id="business_users_list",
    responses=documented(404),
)
async def list_business_users(
    project: CurrentProject, session: DbSession
) -> list[BusinessUserOut]:
    return [_user(u) for u in await users.list_business_users(session, project.id)]


@router.post(
    "/projects/{project_id}/business-users",
    operation_id="business_user_add",
    status_code=201,
    dependencies=Admin,
    responses=documented(404, 409),
)
async def add_business_user(
    body: BusinessUserIn,
    project: CurrentProject,
    org: CurrentOrg,
    caller: CurrentAuth,
    session: DbSession,
) -> BusinessUserOut:
    """Finds the person by login in any case, or creates them (``app_role`` null
    until they sign in). 409 when they're already in the project; 422 for a
    department that isn't the org's."""
    try:
        row = await users.add_business_user(
            session,
            org.id,
            project.id,
            body.login,
            _picks(body.departments),
            added_by=caller.user or LOCAL_LOGIN,
        )
    except users.UnknownDepartmentError as unknown:
        raise HTTPException(status_code=422, detail=str(unknown)) from None
    except ConflictError:
        detail = "They're already a business user of this project"
        raise HTTPException(status_code=409, detail=detail) from None
    await session.commit()
    await areas.resolve(org.id, project.id, ())
    log.info(
        "business_user.added",
        project_id=str(project.id),
        outcome="ok",
        attrs={"business_user_id": str(row.id)} | _counts(row),
    )
    return _user(row)


@router.patch(
    "/projects/{project_id}/business-users/{user_id}",
    operation_id="business_user_patch",
    dependencies=Admin,
    responses=documented(404),
)
async def patch_business_user(
    user_id: uuid.UUID,
    body: BusinessUserPatch,
    project: CurrentProject,
    org: CurrentOrg,
    session: DbSession,
) -> BusinessUserOut:
    """Replace their departments. Open questions keep their routing (ADR 0010 §1)."""
    try:
        row = await users.set_departments(
            session, org.id, project.id, user_id, _picks(body.departments)
        )
    except users.UnknownDepartmentError as unknown:
        raise HTTPException(status_code=422, detail=str(unknown)) from None
    if row is None:
        raise HTTPException(status_code=404, detail="No such business user")
    await session.commit()
    await areas.resolve(org.id, project.id, ())
    log.info(
        "business_user.changed",
        project_id=str(project.id),
        outcome="ok",
        attrs={"business_user_id": str(row.id)} | _counts(row),
    )
    return _user(row)


@router.delete(
    "/projects/{project_id}/business-users/{user_id}",
    operation_id="business_user_remove",
    status_code=204,
    dependencies=Admin,
    responses=documented(404),
)
async def remove_business_user(
    user_id: uuid.UUID, project: CurrentProject, org: CurrentOrg, session: DbSession
) -> Response:
    """Questions already routed to them stay routed (ADR 0010 §1). A CR in sign-off
    waiting only on them closes."""
    # A department change needs no such re-check: a business user keeps at least one
    # department, so no tagged signer lapses, and a lost sign-off flag only adds to
    # what waits.
    if not await users.remove_business_user(session, project.id, user_id):
        raise HTTPException(status_code=404, detail="No such business user")
    await loop.close_project_signing(session, project.id)  # one transaction
    await session.commit()
    await areas.resolve(org.id, project.id, ())
    log.info(
        "business_user.removed",
        project_id=str(project.id),
        outcome="ok",
        attrs={"business_user_id": str(user_id)},
    )
    return Response(status_code=204)
