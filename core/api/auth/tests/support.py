"""Shared test data and builders for the auth tests."""

import json

from core.api.auth.config import AuthSettings
from core.api.auth.tokens import b64url_encode

USERS = {
    "ada": {"password": "a-pw", "role": "admin"},
    "eli": {"password": "e-pw", "role": "editor", "stakeholderRoles": ["comp-owner"]},
    "val": {"password": "v-pw", "role": "viewer"},
}
VENDOR = {
    "sessionUrl": "https://sso.example/api/session",
    "loginUrl": "/sso/login",
    "logoutUrl": "/sso/logout",
    "refreshUrl": "https://sso.example/api/refresh",
    "accessTokenPath": "session.accessToken",
    "userPath": "session.user.email",
    "groupRoleMap": {
        "iq-admins": "admin",
        "iq-editors": "editor",
        "iq-viewers": "viewer",
    },
    "groupStakeholderMap": {"finance": ["finance-head"]},
}


def settings(**values: object) -> AuthSettings:
    """AuthSettings from explicit values, never the process environment."""
    return AuthSettings.model_validate(values)


def jwt(claims: dict[str, object]) -> str:
    """An unsigned JWT: vendor auth reads the claims and trusts TLS, not the signature."""
    return f"e30.{b64url_encode(json.dumps(claims).encode())}.sig"
