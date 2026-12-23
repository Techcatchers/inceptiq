"""The connect flow (ADR 0002 §4, ADR 0003 §2 to §4). Both routes are admin only; the
callback always answers 302.

Connect starts at the system's authorize page, or at its install page for a plugin
that ``connect_starts_at_install``, for one project; the project rides in the nonce
cookie and in ``state``. The callback judges ``state`` before anything else, then
exchanges the code once and stores the project's connection, tokens included. A user
with nothing installed is sent once to the install page, which returns here; a return
from the install page with no code is sent once to authorize.

A plugin that takes credentials connects by a form instead (ADR 0013 §2, ADR 0019
§1): one multipart POST, checked, verified by the plugin and stored only if it passes.

No database transaction is held across a plugin's network calls. Never logged: the
callback's query (it carries the code), any token, or a credentials form (PRD 16 §5).
"""

import json
import uuid
from dataclasses import dataclass
from typing import Annotated, cast
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, JsonValue, SecretStr
from starlette.datastructures import UploadFile  # what request.form() gives

from core.api.auth.config import AuthSettings
from core.api.auth.deps import CurrentAuth, require_admin
from core.api.connection_view import ConnectionOut, connection_out
from core.api.deps import AuthConfig, CurrentProject, DbSession, Plugins, PublicOrigin
from core.api.problems import CREDENTIALS_REFUSED, INVALID, documented
from core.db.repos import profile
from core.integrations import Registry, credentials, service
from core.integrations.service import Cookie, ProjectAccessError, Stage, Verdict
from core.logging import get_logger
from inceptiq_sdk import ModeNotSupported, PluginError
from inceptiq_sdk import VerbNotSupported as NoConnectFlow

Admin = [Depends(require_admin)]
CONNECT_FAILURES = (LookupError, PluginError)
"""What a plugin's connect flow may raise: not enabled, or any plugin error."""
log = get_logger("core.api.connect")

router = APIRouter(prefix="/api", tags=["integrations"], responses=INVALID)


class ConnectStarted(BaseModel):
    redirect_url: str


@dataclass(frozen=True)
class Flow:
    """What every step of the connect flow needs."""

    plugins: Registry
    origin: str
    """Where this request's browser reaches the app (``PublicOrigin``): the callback
    URL and the way back are built on it, and the state is bound to it."""
    auth: AuthSettings
    user: str
    """Who started it: the state is bound to them."""

    def key(self, plugin_id: str) -> bytes:
        """The state's HMAC key (``service.server_key``).

        Raises:
            LookupError: The plugin isn't enabled.
            ModeNotSupported: It has no credentials, so no connect flow.
        """
        digest = self.plugins.secret_digest(plugin_id)
        return service.server_key(self.auth.token_secret, digest)

    def back(
        self,
        plugin_id: str,
        error: str | None = None,
        project_id: uuid.UUID | None = None,
        **extra: str,
    ) -> Response:
        """Back to the Integrations page, which opens the scope step or shows
        ``error``. The nonce cookie is spent either way."""
        query = (
            {"connect": plugin_id}
            | ({"project": str(project_id)} if project_id else {})
            | ({"error": error} if error else {})
            | extra
        )
        url = f"{self.origin}/integrations/?{urlencode(query)}"
        return self.forget(RedirectResponse(url, status_code=302))

    def redirect_uri(self, plugin_id: str) -> str:
        return f"{self.origin}/api/integrations/{plugin_id}/callback"

    def remember(
        self, response: Response, stage: Stage, project_id: uuid.UUID, nonce: str
    ) -> None:
        """The nonce and the project, in a cookie only the callback's path receives."""
        response.set_cookie(
            service.COOKIE,
            service.cookie_value(stage, project_id, nonce),
            max_age=service.COOKIE_TTL_S,
            path=service.COOKIE_PATH,
            httponly=True,
            secure=self.auth.cookie_secure,
            samesite="lax",
        )

    def forget(self, response: Response) -> Response:
        response.delete_cookie(
            service.COOKIE,
            path=service.COOKIE_PATH,
            httponly=True,
            secure=self.auth.cookie_secure,
            samesite="lax",
        )
        return response

    async def begin(
        self, plugin_id: str, project_id: uuid.UUID, stage: Stage
    ) -> tuple[str, str]:
        """A fresh nonce, and the plugin's URL carrying the state made from it."""
        nonce = service.new_nonce()
        state = service.state_for(
            nonce,
            stage=stage,
            key=self.key(plugin_id),
            user=self.user,
            plugin_id=plugin_id,
            project_id=project_id,
            origin=self.origin,
        )
        url = await self.plugins.begin_connect(
            plugin_id,
            state=state,
            redirect_uri=self.redirect_uri(plugin_id),
            install=stage is Stage.INSTALL,
        )
        return url, nonce

    async def redirect(self, plugin_id: str, cookie: Cookie, stage: Stage) -> Response:
        """One onward redirect to the system, with a fresh state for ``stage``."""
        try:
            url, nonce = await self.begin(plugin_id, cookie.project_id, stage)
        except CONNECT_FAILURES as exc:  # the plugin failed: not a state problem
            _denied(plugin_id, exc)
            return self.back(plugin_id, Verdict.UNVERIFIED, cookie.project_id)
        response = RedirectResponse(url, status_code=302)
        self.remember(response, stage, cookie.project_id, nonce)
        return response


def _flow(
    caller: CurrentAuth, plugins: Plugins, origin: PublicOrigin, auth: AuthConfig
) -> Flow:
    return Flow(plugins, origin, auth, caller.user or "")


ConnectFlow = Annotated[Flow, Depends(_flow)]


def _denied(plugin_id: str, exc: Exception) -> None:
    log.warning(
        "plugin.connected",
        plugin_id=plugin_id,
        outcome="denied",
        error={"kind": type(exc).__name__},
    )


@router.post(
    "/projects/{project_id}/integrations/{plugin_id}/connect",
    operation_id="integration_connect",
    dependencies=Admin,
)
async def connect(
    plugin_id: str,
    project: CurrentProject,
    response: Response,
    session: DbSession,
    flow: ConnectFlow,
) -> ConnectStarted:
    """Connect, or reconnect, this project: the URL to send the browser to, plus the
    nonce cookie."""
    await session.commit()  # no transaction across the plugin call
    try:
        installs = flow.plugins.starts_at_install(plugin_id)
        stage = Stage.INSTALL if installs else Stage.AUTHORIZE
        url, nonce = await flow.begin(plugin_id, project.id, stage)
    except LookupError:
        raise HTTPException(status_code=404, detail="Not enabled") from None
    except (ModeNotSupported, NoConnectFlow) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    flow.remember(response, stage, project.id, nonce)
    return ConnectStarted(redirect_url=url)


async def _exchange(
    request: Request, plugin_id: str, cookie: Cookie, session: DbSession, flow: Flow
) -> Response:
    """Only after ``state`` checked out: the gate, one exchange, then store."""
    org = await profile.get_org(session)
    if org is None:
        return flow.back(plugin_id, Verdict.STATE)
    try:
        project = await service.require_project(session, org.id, cookie.project_id)
    except ProjectAccessError:
        return flow.back(plugin_id, Verdict.STATE)
    await session.commit()  # no transaction across the plugin's network calls
    try:
        result = await flow.plugins.finish_connect(
            plugin_id,
            params=dict(request.query_params),
            redirect_uri=flow.redirect_uri(plugin_id),
        )
    except CONNECT_FAILURES as exc:
        _denied(plugin_id, exc)
        return flow.back(plugin_id, Verdict.UNVERIFIED, project.id)
    if result is None:  # authorized, nothing installed: one hop to install
        if cookie.stage is Stage.AUTHORIZE:
            return await flow.redirect(plugin_id, cookie, Stage.INSTALL)
        return flow.back(plugin_id, "not_installed", project.id)
    await service.store(
        session,
        flow.plugins,
        project,
        result,
        plugin_id=plugin_id,
        created_by=flow.user,
    )
    return flow.back(plugin_id, project_id=project.id)


@router.get(
    "/integrations/{plugin_id}/callback",
    operation_id="integration_callback",
    dependencies=Admin,
    status_code=302,
    response_class=RedirectResponse,
)
async def callback(
    plugin_id: str, request: Request, session: DbSession, flow: ConnectFlow
) -> Response:
    """Judge ``state`` first, and exchange nothing without it."""
    try:
        key = flow.key(plugin_id)
    except CONNECT_FAILURES:  # not enabled, or no credentials: no flow could start
        return flow.back(plugin_id, Verdict.STATE)
    cookie = service.parse_cookie(request.cookies.get(service.COOKIE))
    verdict = service.judge(
        request.query_params,
        cookie,
        key=key,
        user=flow.user,
        plugin_id=plugin_id,
        origin=flow.origin,
    )
    if cookie and verdict is Verdict.REVERIFY:
        return await flow.redirect(plugin_id, cookie, Stage.VERIFY)
    if verdict is Verdict.UPDATED:  # access changed on the system: the page refreshes
        return flow.back(plugin_id, updated="1")
    if cookie is None or verdict is not Verdict.EXCHANGE:
        return flow.back(plugin_id, verdict)
    return await _exchange(request, plugin_id, cookie, session, flow)


FORM_OVERHEAD = 64 * 1024
"""The form's fields and multipart framing, beside the file."""
FILE_TOO_BIG = "The file is over 20 MB"


def _credentials_body() -> dict[str, object]:
    form = {
        "type": "object",
        "required": ["config"],
        "properties": {
            "config": {"type": "string", "description": "JSON: the connection fields"},
            "secrets": {"type": "string", "description": "JSON: the secret fields"},
            "file": {"type": "string", "format": "binary"},
        },
    }
    content = {"multipart/form-data": {"schema": form}}
    return {"requestBody": {"required": True, "content": content}}


def _object(raw: object) -> dict[str, object]:
    """A form field holding a JSON object.

    Raises:
        CredentialsRefused: ``invalid_field``, it isn't one.
    """
    try:
        parsed: object = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        raise credentials.CredentialsRefused("invalid_field")
    return cast("dict[str, object]", parsed)


def _secrets(raw: object) -> dict[str, SecretStr]:
    found = _object(raw)
    if not all(isinstance(value, str) for value in found.values()):
        raise credentials.CredentialsRefused("invalid_field")
    return {name: SecretStr(str(value)) for name, value in found.items()}


async def _upload(part: object) -> credentials.Upload | None:
    if not isinstance(part, UploadFile):
        return None
    content = await part.read(credentials.MAX_FILE_BYTES + 1)
    if len(content) > credentials.MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail=FILE_TOO_BIG)
    return credentials.Upload(part.filename or "database", content)


async def _form(request: Request) -> credentials.Form:
    """The multipart form, refused by its declared length before any of it is read."""
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(status_code=411, detail="Send the form with its length")
    if int(length) > credentials.MAX_FILE_BYTES + FORM_OVERHEAD:
        raise HTTPException(status_code=413, detail=FILE_TOO_BIG)
    async with request.form(
        max_files=1, max_fields=2, max_part_size=FORM_OVERHEAD
    ) as form:
        config = cast("dict[str, JsonValue]", _object(form.get("config")))
        secrets = _secrets(form.get("secrets", "{}"))
        file = await _upload(form.get("file"))
    return credentials.Form(config, secrets, file)


@router.post(
    "/projects/{project_id}/connections/{plugin_id}/credentials",
    operation_id="integration_credentials",
    dependencies=Admin,
    responses=CREDENTIALS_REFUSED | documented(404, 409, 411, 413),
    openapi_extra=_credentials_body(),
)
async def connect_credentials(
    plugin_id: str,
    project: CurrentProject,
    request: Request,
    session: DbSession,
    plugins: Plugins,
    caller: CurrentAuth,
) -> ConnectionOut:
    """Connect, edit or reconnect a credentials plugin or route for this project
    (ADR 0013 §2). Saving is the test: the plugin checks the credentials first, and
    nothing is stored on a refusal (``422`` ``credentials_refused``). On an edit, a
    blank secret keeps the stored one and no file keeps the stored file."""
    form = await _form(request)
    try:
        row = await credentials.connect(
            session, plugins, project, plugin_id, form, by=caller.user or ""
        )
    except LookupError:
        raise HTTPException(status_code=404, detail="Not enabled") from None
    except credentials.NotCredentials:
        detail = "This integration connects by signing in, not by a form"
        raise HTTPException(status_code=409, detail=detail) from None
    return connection_out(await service.refresh(session, plugins, row), admin=True)
