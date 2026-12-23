"""The business profile: the org, its people and its projects (ADR 0002 §2).

One org per deployment for the MVP; ``PUT /api/org`` creates it on the first call and
seeds a person for every built-in user. Reads are open to any signed-in user; every
write is admin only. Plain CRUD, so the routes call the repositories directly.
"""

import hashlib
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from core.api.auth.deps import CurrentAuth, is_admin, require_admin
from core.api.deps import LOCAL_LOGIN, AuthConfig, CurrentOrg, DbSession
from core.db import ConflictError
from core.db.repos import profile as repo
from core.db.rows import Org, Person, Project

LOGO_MAX_BYTES = 256 * 1024
LOGO_TYPES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
"""No SVG: it can carry script."""
IDENTITY_KEY = re.compile(r"^(email|[a-z][a-z0-9_]*)$")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
MAX_IDENTITIES = 10
MAX_IDENTITY_LENGTH = 200

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")]
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Admin = [Depends(require_admin)]

router = APIRouter(prefix="/api", tags=["profile"])


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _identity(key: str, given: str) -> str:
    login = given.strip()
    if not IDENTITY_KEY.match(key) or not login:
        msg = f"{key!r}: keys are a plugin ID or 'email', values non-empty"
        raise ValueError(msg)
    if len(login) > MAX_IDENTITY_LENGTH:
        msg = f"{key!r}: at most {MAX_IDENTITY_LENGTH} characters"
        raise ValueError(msg)
    if key == "email" and "@" in login:
        return hashlib.sha256(login.lower().encode()).hexdigest()
    if key == "email" and not SHA256_HEX.match(login):
        msg = "email: an address, or the sha256 already stored"
        raise ValueError(msg)
    return login


def _identities(value: dict[str, str | None]) -> dict[str, str | None]:
    """``email`` is stored as the sha256 of the lowercased address, never the address.
    A value that is already a hash passes, so a read-modify-write round trip
    doesn't hash it twice. ``None`` deletes that key (the patch merges per key)."""
    if len(value) > MAX_IDENTITIES:
        msg = f"at most {MAX_IDENTITIES} identities"
        raise ValueError(msg)
    return {
        key: None if given is None else _identity(key, given)
        for key, given in value.items()
    }


class OrgIn(Body):
    slug: Slug
    name: Text


class PersonPatch(Body):
    """Omitted (or null) fields stay as they are. Departments are per project, on
    business users (ADR 0014 §6)."""

    display_name: Text | None = None
    identities: Annotated[dict[str, str | None], AfterValidator(_identities)] | None = (
        None
    )
    """Merged per key into the stored ones: a key given is set, a key given ``null``
    is deleted, a key not given stays (ADR 0011 §6: "This is…" sets one key)."""


ProjectName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
"""A project's name: Home's headline wraps it, so 60 characters at most."""


class ProjectIn(Body):
    """The server makes the slug from the name (ADR 0014 §1): a ``slug`` is 422."""

    name: ProjectName


class ProjectPatch(Body):
    """A rename; the slug never changes (``slug`` is 422)."""

    name: ProjectName


def _sniff(content: bytes) -> str | None:
    for magic, media_type in LOGO_TYPES:
        if content.startswith(magic):
            return media_type
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _read_logo(request: Request) -> bytes:
    """The body, refused as soon as it passes the limit rather than after."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > LOGO_MAX_BYTES:
            raise HTTPException(status_code=413, detail="The logo is over 256 KB")
    return bytes(content)


def _logo_body() -> dict[str, object]:
    binary = {"schema": {"type": "string", "format": "binary"}}
    types = ("image/png", "image/jpeg", "image/webp")
    return {"requestBody": {"required": True, "content": dict.fromkeys(types, binary)}}


@router.get("/org", operation_id="org_get")
async def get_org(org: CurrentOrg) -> Org:
    return org


@router.put("/org", operation_id="org_put", dependencies=Admin)
async def put_org(body: OrgIn, session: DbSession, auth: AuthConfig) -> Org:
    """Create the org on the first call, and seed a person per built-in user, so an
    admin can map teammates before they sign in."""
    try:
        org, created = await repo.put_org(session, slug=body.slug, name=body.name)
    except ConflictError:
        raise HTTPException(
            status_code=409, detail="The org was just created"
        ) from None
    for login, user in auth.ui_auth_users_json.items() if created else ():
        await repo.ensure_person(session, login=login, app_role=user.role, seen=False)
    await session.commit()
    return org


@router.get(
    "/org/logo",
    operation_id="org_logo_get",
    response_class=Response,
    responses={200: {"content": {"image/*": {}}}},
)
async def get_logo(session: DbSession) -> Response:
    logo = await repo.get_logo(session)
    if logo is None:
        raise HTTPException(status_code=404, detail="No logo")
    content, media_type = logo
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
    return Response(content=content, media_type=media_type, headers=headers)


@router.put(
    "/org/logo",
    operation_id="org_logo_put",
    status_code=204,
    dependencies=Admin,
    openapi_extra=_logo_body(),
)
async def put_logo(request: Request, session: DbSession) -> None:
    """A PNG, JPEG or WebP of at most 256 KB, as the raw body. The type is read from
    the bytes, not from the header."""
    content = await _read_logo(request)
    if (media_type := _sniff(content)) is None:
        raise HTTPException(status_code=415, detail="PNG, JPEG or WebP only")
    if not await repo.put_logo(session, content, media_type):
        raise HTTPException(status_code=404, detail="The org isn't created yet")
    await session.commit()


@router.get("/people", operation_id="people_list")
async def list_people(session: DbSession, caller: CurrentAuth) -> list[Person]:
    """Everyone sees who is in the org; ``identities`` (accounts in other systems and an
    email hash) go to admins only, the one who links them."""
    org = await repo.get_org(session)
    people = await repo.list_people(session, org.id) if org else []
    if is_admin(caller):
        return people
    return [p.model_copy(update={"identities": {}}) for p in people]


@router.patch("/people/{person_id}", operation_id="person_patch", dependencies=Admin)
async def patch_person(
    person_id: uuid.UUID, body: PersonPatch, org: CurrentOrg, session: DbSession
) -> Person:
    """People come from auth, so there is no create or delete. ``app_role`` always
    mirrors auth and can't be set here."""
    changes = body.model_dump(exclude_none=True)
    if body.identities is not None:
        changes["identities"] = body.identities  # its nulls delete keys
    person = await repo.patch_person(session, org.id, person_id, changes)
    if person is None:
        raise HTTPException(status_code=404, detail="No such person")
    if len(person.identities) > MAX_IDENTITIES:  # rolled back: never committed
        detail = f"identities: at most {MAX_IDENTITIES} identities"
        raise HTTPException(status_code=422, detail=detail)
    await session.commit()
    return person


@router.get("/projects", operation_id="projects_list")
async def list_projects(session: DbSession) -> list[Project]:
    org = await repo.get_org(session)
    return await repo.list_projects(session, org.id) if org else []


@router.post(
    "/projects", operation_id="project_create", status_code=201, dependencies=Admin
)
async def create_project(
    body: ProjectIn, session: DbSession, caller: CurrentAuth
) -> Project:
    """409 without an org, or when the org has a project of this name (trimmed, any
    case). The caller is its owner."""
    me = await repo.ensure_person(
        session,
        login=caller.user or LOCAL_LOGIN,
        app_role=caller.role or "admin",
        seen=False,
    )
    try:
        project = await repo.create_project(
            session, name=body.name, created_by=me.id if me else None
        )
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    await session.commit()
    return project


@router.patch(
    "/projects/{project_id}", operation_id="project_patch", dependencies=Admin
)
async def patch_project(
    project_id: uuid.UUID, body: ProjectPatch, org: CurrentOrg, session: DbSession
) -> Project:
    try:
        project = await repo.patch_project(session, org.id, project_id, name=body.name)
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    if project is None:
        raise HTTPException(status_code=404, detail="No such project")
    await session.commit()
    return project
