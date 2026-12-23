"""Request dependencies shared by the routers (PRD 13 §7). Only core.api imports FastAPI,
and only core.db imports SQLAlchemy, so the session type comes through core.db."""

import re
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request

from core.api.auth.config import AuthSettings
from core.api.auth.deps import CurrentAuth
from core.cr.schema_base import CR_ID
from core.cr.schemas import QUESTION_ID
from core.db import Session, get_session
from core.db.cr_rows import CrRow
from core.db.repos import crs, profile, questions
from core.db.rows import Org, Person, Project
from core.integrations import Registry
from core.integrations.service import require_project
from core.settings import Settings, as_origin


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _registry(request: Request) -> Registry:
    registry: Registry = request.app.state.registry
    return registry


def _auth(request: Request) -> AuthSettings:
    auth: AuthSettings = request.app.state.auth
    return auth


DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(_settings)]
Plugins = Annotated[Registry, Depends(_registry)]
AuthConfig = Annotated[AuthSettings, Depends(_auth)]


def _first(value: str | None) -> str | None:
    return value.split(",")[0].strip() if value else None


def _public_origin(request: Request, settings: AppSettings, auth: AuthConfig) -> str:
    """``IQ_PUBLIC_URL`` when set (always, off a developer's machine). Locally without
    it (``AuthSettings.is_local``), this request's own origin, so a tunnel URL that
    changes needs no setting: the first ``X-Forwarded-Proto`` or the request's scheme,
    and the first ``X-Forwarded-Host`` or ``Host``. Anywhere else the headers are never
    read: a header-derived host there would be host-header injection.

    Raises:
        HTTPException: 400, the result isn't an http(s) origin. Nothing falls back.
    """
    if settings.public_url is not None:
        return settings.public_url
    if not auth.is_local:  # the lifespan refuses to start like this
        raise HTTPException(status_code=500, detail="IQ_PUBLIC_URL isn't set")
    headers = request.headers
    scheme = _first(headers.get("x-forwarded-proto")) or request.url.scheme
    host = _first(headers.get("x-forwarded-host")) or headers.get("host", "")
    try:
        return as_origin(f"{scheme}://{host}")
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Bad Host or X-Forwarded-*"
        ) from None


PublicOrigin = Annotated[str, Depends(_public_origin)]
"""Where this request's browser reaches the app: OAuth callbacks and links back."""


async def _org(session: DbSession) -> Org:
    org = await profile.get_org(session)
    if org is None:
        raise HTTPException(status_code=404, detail="The org isn't created yet")
    return org


CurrentOrg = Annotated[Org, Depends(_org)]
"""The deployment's org, or 404 until it is created."""


async def _project(
    project_id: uuid.UUID, session: DbSession, org: CurrentOrg
) -> Project:
    return await require_project(session, org.id, project_id)


CurrentProject = Annotated[Project, Depends(_project)]
"""The path's project, through the one gate (ADR 0003 §2); 404 when it refuses."""


LOCAL_LOGIN = "local"
"""The person behind requests while auth is off (development only)."""


async def _person(session: DbSession, org: CurrentOrg, caller: CurrentAuth) -> Person:
    """The caller as a person of the org, created on first sight (auth owns logins)."""
    person = await profile.ensure_person(
        session,
        login=caller.user or LOCAL_LOGIN,
        app_role=caller.role or "admin",
        seen=False,
    )
    if person is None:  # pragma: no cover - CurrentOrg already proved the org exists
        raise HTTPException(status_code=404, detail="The org isn't created yet")
    await session.commit()
    return person


CurrentPerson = Annotated[Person, Depends(_person)]


async def _cr(
    cr_id: Annotated[str, Path(pattern=CR_ID)], session: DbSession, org: CurrentOrg
) -> CrRow:
    """The path's CR, through its project's gate; 404 when either refuses."""
    cr = await crs.get_cr(session, cr_id)
    if cr is None or cr.org_id != org.id:
        raise HTTPException(status_code=404, detail="No such change request")
    await require_project(session, org.id, cr.project_id)
    return cr


CurrentCr = Annotated[CrRow, Depends(_cr)]


TRACEPARENT = re.compile(r"^[0-9a-f]{2}-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")


@dataclass(frozen=True)
class Trace:
    request_id: str
    traceparent: str | None


def _trace(request: Request) -> Trace:
    """The caller's ``X-Request-ID`` (or a new one) and a well-formed W3C
    ``traceparent``, passed on to queued work (PRD 16)."""
    given = request.headers.get("x-request-id", "")
    request_id = (
        given if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", given) else uuid.uuid4().hex
    )
    parent = request.headers.get("traceparent")
    return Trace(
        request_id=request_id,
        traceparent=parent if parent and TRACEPARENT.match(parent) else None,
    )


RequestTrace = Annotated[Trace, Depends(_trace)]


async def _question(
    question_id: Annotated[str, Path(pattern=QUESTION_ID)],
    session: DbSession,
    org: CurrentOrg,
) -> str:
    """The path's question, through its CR's project gate, as ``_cr`` does; 404 when
    either refuses."""
    found = await questions.get_question(session, question_id)
    cr = await crs.get_cr(session, found.cr_id) if found else None
    if cr is None or cr.org_id != org.id:
        raise HTTPException(status_code=404, detail="No such question")
    await require_project(session, org.id, cr.project_id)
    return question_id


CurrentQuestion = Annotated[str, Depends(_question)]
"""The ID of a question the caller may reach."""
