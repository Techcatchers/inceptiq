"""Who is calling, set on request.state by the gate and read by route dependencies."""

from dataclasses import dataclass

from starlette.requests import Request

from core.api.auth.config import Role


@dataclass(frozen=True)
class AuthContext:
    enabled: bool  # False only when auth is off (development)
    user: str | None = None
    role: Role | None = None


def auth_context(request: Request) -> AuthContext:
    """The caller's context. Missing means the gate didn't run, so deny by default."""
    context: object = getattr(request.state, "auth", None)
    return context if isinstance(context, AuthContext) else AuthContext(enabled=True)
