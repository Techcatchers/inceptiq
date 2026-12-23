"""/api/auth/*. The status call is the SPA's one
bootstrap channel (PRD 06 §5): it always answers 200, even signed out, because a 401 there
would make the SPA re-check forever. Signed in, it also upserts the caller as a person
(ADR 0002 §2): auth gives identity and the app role only (ADR 0014).
"""

import hmac
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from core.api.auth.config import AuthSettings, Role
from core.api.auth.cookies import (
    clear_session_cookie,
    session_token,
    set_session_cookie,
)
from core.api.auth.tokens import InvalidTokenError, sign_token, verify_token
from core.api.auth.vendor import VendorAuth
from core.api.deps import DbSession
from core.db.repos.profile import ensure_person


class _CamelOut(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class LoginIn(BaseModel):
    username: str
    password: str


class LoginOut(_CamelOut):
    token: str
    expires_in: int
    role: Role


class StatusOut(_CamelOut):
    enabled: bool
    mode: Literal["builtin", "custom"] | None = None
    authenticated: bool = False
    user: str | None = None
    role: Role | None = None
    login_url: str | None = None
    logout_url: str | None = None


async def _seen(session: DbSession, status: StatusOut) -> StatusOut:
    """Upsert the signed-in caller: the first sign-in finds a person the business
    added as a business user, in any case, and sets their app role."""
    if not (status.authenticated and status.user and status.role):
        return status
    person = await ensure_person(
        session, login=status.user, app_role=status.role, seen=True
    )
    if person is not None:  # no org yet: nothing to upsert into
        await session.commit()
    return status


def make_auth_router(settings: AuthSettings, vendor: VendorAuth | None) -> APIRouter:
    router = APIRouter(prefix="/api/auth", tags=["auth"])

    @router.post("/login", operation_id="auth_login")
    async def login(body: LoginIn, response: Response) -> LoginOut:
        if settings.mode != "builtin":
            raise HTTPException(status_code=404, detail="Built-in sign-in is off")
        user = settings.ui_auth_users_json.get(body.username)
        expected = user.password.get_secret_value() if user else ""
        if not user or not hmac.compare_digest(
            expected.encode(), body.password.encode()
        ):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        ttl = settings.ui_auth_session_ttl_seconds
        token = sign_token(
            user=body.username,
            role=user.role,
            ttl_seconds=ttl,
            secret=settings.token_secret,
        )
        set_session_cookie(response, token, settings)
        return LoginOut(token=token, expires_in=ttl, role=user.role)

    @router.get("/status", operation_id="auth_status")
    async def status(
        request: Request, response: Response, session: DbSession
    ) -> StatusOut:
        if vendor:
            identity = await vendor.resolve(request.headers.get("cookie", ""))
            return await _seen(
                session,
                StatusOut(
                    enabled=True,
                    mode="custom",
                    authenticated=identity.status == "ok",
                    user=identity.user,
                    role=identity.role,
                    login_url=vendor.cfg.login_url,
                    logout_url=vendor.cfg.logout_url,
                ),
            )
        if settings.mode == "off":
            return StatusOut(enabled=False)
        token = session_token(request)
        try:
            claims = verify_token(token or "", settings.token_secret)
        except InvalidTokenError:
            return StatusOut(enabled=True, mode="builtin")
        user = settings.ui_auth_users_json.get(claims.sub)
        if token is None or user is None:
            return StatusOut(enabled=True, mode="builtin")
        set_session_cookie(
            response, token, settings
        )  # a bearer-only session gets its cookie
        return await _seen(
            session,
            StatusOut(
                enabled=True,
                mode="builtin",
                authenticated=True,
                user=claims.sub,
                role=claims.role,
            ),
        )

    @router.post("/logout", status_code=204, operation_id="auth_logout")
    async def logout(response: Response) -> None:
        """Expire the httpOnly cookie, which page scripts can't clear themselves."""
        clear_session_cookie(response, settings)

    return router
