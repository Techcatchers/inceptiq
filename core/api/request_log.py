"""One log line per request (PRD 16 §2): ``http.response``, with the route template,
the status and the duration. Never the raw path or the query: an OAuth callback's
query carries a one-time code (PRD 16 §5)."""

import time
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response

from core.logging import get_logger

UNMATCHED = "<unmatched>"
QUIET_ROUTES = frozenset({"/api/health"})
"""Probed every few seconds, so logged at DEBUG."""

log = get_logger("core.api.http")

type Next = Callable[[Request], Awaitable[Response]]


def _route(request: Request) -> str:
    """The matched route's template. A request the gate refused never reached the
    router, so it has none."""
    path = getattr(request.scope.get("route"), "path", None)
    return path if isinstance(path, str) else UNMATCHED


def _outcome(status: int) -> str:
    if status < 400:
        return "ok"
    return "denied" if status in {401, 403} else "error"


async def log_requests(request: Request, call_next: Next) -> Response:
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error(
            "http.response",
            http={"method": request.method, "route": _route(request), "status": 500},
            outcome="error",
            duration_ms=round((time.perf_counter() - started) * 1000),
            error={"kind": type(exc).__name__},
        )
        raise
    route = _route(request)
    emit = log.debug if route in QUIET_ROUTES else log.info
    emit(
        "http.response",
        http={"method": request.method, "route": route, "status": response.status_code},
        outcome=_outcome(response.status_code),
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return response
