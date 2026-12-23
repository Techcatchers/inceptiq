"""Per-route checks on top of the gate. Auth off allows all."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from core.api.auth.config import ROLE_RANK
from core.api.auth.context import AuthContext, auth_context

CurrentAuth = Annotated[AuthContext, Depends(auth_context)]


def is_admin(context: AuthContext) -> bool:
    """For routes open to everyone that show admins more. Auth off counts as admin."""
    return not context.enabled or context.role == "admin"


def require_admin(request: Request) -> None:
    """Dependency for admin-only routes: settings, integrations, projects."""
    if not is_admin(auth_context(request)):
        raise HTTPException(status_code=403, detail="Forbidden: admin only")


def require_editor(request: Request) -> None:
    """Dependency for a read only someone who can act on it may make. The gate already
    makes every mutation editor or above (gate.py), so this is for a GET whose content
    is of no use to a viewer: the composer's waiting tickets, which only an editor or
    an admin can turn into a request."""
    context = auth_context(request)
    if not context.enabled:  # auth off: development
        return
    if context.role is None or ROLE_RANK[context.role] < ROLE_RANK["editor"]:
        raise HTTPException(
            status_code=403, detail="Forbidden: editors and admins only"
        )


def assert_can_delete(request: Request, owner: str | None) -> None:
    """Call in delete handlers after loading the record: admins delete anything, editors
    only what they created, viewers nothing (the gate already stops them)."""
    context = auth_context(request)
    if not context.enabled or context.role == "admin":
        return
    if context.role == "editor" and owner is not None and owner == context.user:
        return
    raise HTTPException(
        status_code=403, detail="Forbidden: you can only delete what you created"
    )
