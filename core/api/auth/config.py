"""Auth configuration (PRD 06 §5), validated once at boot: a malformed
value stops the app instead of locking users out or granting the wrong role.
"""

import hashlib
import json
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type Role = Literal["viewer", "editor", "admin"]
ROLE_RANK: dict[Role, int] = {"viewer": 0, "editor": 1, "admin": 2}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BuiltinUser(_Strict):
    """One entry of UI_AUTH_USERS_JSON: {"priya": {"password": "...", "role": "editor"}}."""

    password: SecretStr = Field(min_length=1)
    role: Role
    stakeholder_roles: list[str] = Field(
        default_factory=list[str], alias="stakeholderRoles"
    )
    """Note: dropped since ADR 0014 (departments are the business's, per project).
    Declared and never read, so an old ``.env`` still boots and a typo still fails."""


class VendorAuthConfig(_Strict):
    """CUSTOM_AUTH: a vendor session replaces built-in auth (see vendor.py)."""

    session_url: str = Field(alias="sessionUrl", min_length=1)
    login_url: str = Field(alias="loginUrl", min_length=1)
    access_token_path: str = Field(alias="accessTokenPath", min_length=1)
    user_path: str = Field(alias="userPath", min_length=1)
    groups_path: str = Field(default="groups", alias="groupsPath")
    group_role_map: dict[str, Role] = Field(alias="groupRoleMap", min_length=1)
    group_stakeholder_map: dict[str, list[str]] = Field(
        default_factory=dict[str, list[str]], alias="groupStakeholderMap"
    )
    """Note: dropped since ADR 0014; declared and never read, as above."""
    logout_url: str | None = Field(default=None, alias="logoutUrl")
    refresh_url: str | None = Field(default=None, alias="refreshUrl")
    cache_ttl_seconds: float = Field(default=30.0, alias="cacheTtlSeconds", gt=0)


class AuthSettings(BaseSettings):
    """Read from the environment. CUSTOM_AUTH wins over UI_AUTH_USERS_JSON."""

    model_config = SettingsConfigDict(
        extra="ignore", frozen=True, env_ignore_empty=True
    )

    environment: str = "development"
    ui_auth_users_json: dict[str, BuiltinUser] = Field(
        default_factory=dict[str, BuiltinUser]
    )
    ui_auth_session_ttl_seconds: int = Field(default=1800, gt=0)
    ui_auth_cookie_secure: bool | None = None
    custom_auth: VendorAuthConfig | None = None

    @property
    def is_local(self) -> bool:
        """A developer's own machine: ``ENVIRONMENT=development`` exactly. GCP's
        ``dev`` and ``demo`` are deployed, so not local. Only here may auth be off
        (everyone is then an admin), cookies go without ``Secure``, CORS allows any
        origin and the public origin comes from the request."""
        return self.environment == "development"

    @property
    def mode(self) -> Literal["custom", "builtin", "off"]:
        if self.custom_auth:
            return "custom"
        return "builtin" if self.ui_auth_users_json else "off"

    @property
    def cookie_secure(self) -> bool:
        if self.ui_auth_cookie_secure is not None:
            return self.ui_auth_cookie_secure
        return not self.is_local

    @property
    def token_secret(self) -> str:
        """Derived from the users JSON, so changing any user signs everyone out."""
        canonical = json.dumps(
            {
                name: [user.password.get_secret_value(), user.role]
                for name, user in sorted(self.ui_auth_users_json.items())
            }
        )
        return hashlib.sha256(canonical.encode()).hexdigest()

    @model_validator(mode="after")
    def _required_outside_local(self) -> Self:
        if self.is_local:
            return self
        if self.mode == "off":
            msg = "Auth is required outside local development: set UI_AUTH_USERS_JSON or CUSTOM_AUTH."
            raise ValueError(msg)
        # The backend dials these and trusts the reply without checking the JWT
        # signature, so TLS is the trust anchor (loginUrl/logoutUrl are browser paths).
        vendor = self.custom_auth
        for url in (vendor.session_url, vendor.refresh_url) if vendor else ():
            if url and not url.lower().startswith("https://"):
                msg = f"CUSTOM_AUTH URL {url!r} must use https:// outside local development."
                raise ValueError(msg)
        return self
