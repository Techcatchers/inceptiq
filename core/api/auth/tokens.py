"""Signed session tokens for built-in auth:
base64url(JSON claims) "." base64url(HMAC-SHA256). Stateless; expiry is in the claims.
"""

import base64
import hashlib
import hmac
import json
import time

from pydantic import BaseModel, ValidationError

from core.api.auth.config import Role


class Claims(BaseModel):
    sub: str
    role: Role
    exp: int


class InvalidTokenError(ValueError):
    """Malformed, tampered with, or expired."""


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _signature(body: str, secret: str) -> str:
    return b64url_encode(
        hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    )


def sign_token(*, user: str, role: Role, ttl_seconds: int, secret: str) -> str:
    claims = {"sub": user, "role": role, "exp": int(time.time()) + ttl_seconds}
    body = b64url_encode(
        json.dumps(claims, separators=(",", ":"), sort_keys=True).encode()
    )
    return f"{body}.{_signature(body, secret)}"


def verify_token(token: str, secret: str) -> Claims:
    body, _, signature = token.partition(".")
    if not signature or not hmac.compare_digest(_signature(body, secret), signature):
        raise InvalidTokenError("bad signature")
    try:
        claims = Claims.model_validate_json(b64url_decode(body))
    except (ValidationError, ValueError) as exc:
        raise InvalidTokenError("bad claims") from exc
    if claims.exp < int(time.time()):
        raise InvalidTokenError("expired")
    return claims
