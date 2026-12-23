"""RFC 9457 ``application/problem+json`` errors (PRD 13 §7), for every error a route
raises, with field errors that never hold a value: FastAPI's default 422 echoes each
invalid input. ``request_id`` joins once the request-ID middleware exists.

A dead authorization is ``409`` with ``type`` ``reconnect_needed`` (ADR 0003 §3): the
page shows Reconnect to admins and "ask an admin" to everyone else. A ticket filter the
system refused is ``422`` with ``type`` ``filter_refused`` and the system's own words as
``detail`` (ADR 0011 §4), for the admin who wrote it. A credentials form refused is
``422`` with ``type`` ``credentials_refused``, a fixed ``reason`` and fixed words, never
the server's (ADR 0013 §2).

ADR 0015: Approve on a stale snapshot (a contract closed since the CR simulated) is
``409`` with ``type`` ``stale_snapshot``. Change this refused is ``409`` with ``type``
``not_followable``, a ``reason`` and the ``cr`` to open (``FollowRefusedProblem``); on a
CR that isn't the project's, ``422`` with ``type`` ``unknown_parent``.

CR-1061: Approve on a simulation that didn't hold (``core.cr.held``) is ``409`` with
``type`` ``simulation_not_held`` and ``held.refusal``'s words as ``detail``."""

from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Literal, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from core.cr.approval import SimulationNotHeld, StaleSnapshot
from core.cr.lineage import NotFollowableError, RefusalReason, UnknownParentError
from core.cr.schema_base import CrId
from core.cr.simulate import UnknownExampleError
from core.engine.payout import NoPolicyError, RuleError
from core.integrations.credentials import CredentialsRefused
from core.integrations.service import ProjectAccessError
from core.integrations.tokens import ReconnectNeeded
from core.lifecycle.machine import TransitionError
from inceptiq_sdk import InvalidFilter

MEDIA_TYPE = "application/problem+json"


class FieldProblem(BaseModel):
    field: str
    message: str


class Problem(BaseModel):
    """RFC 9457's fields, plus ``errors``: one per invalid field, never its value."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    """The request's path, without its query: a callback's query carries a code."""
    errors: list[FieldProblem]


INVALID: dict[int | str, dict[str, object]] = {
    422: {"model": Problem, "description": "Invalid input, as application/problem+json"}
}
"""Every router declares it, so the OpenAPI contract shows the 422 the API sends."""


NO_NUL = r"^[^\x00]*$"
"""A search can't hold a NUL: Postgres text refuses one, so it is a 422, not a 500."""


def documented(*statuses: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI entries for the problems a route sends, so the web's types know them."""
    return {
        status: {"model": Problem, "description": HTTPStatus(status).phrase}
        for status in statuses
    }


type RefusedReason = Literal[
    "invalid_field",
    "address_refused",
    "auth_refused",
    "role_can_write",
    "tls_failed",
    "unreachable",
    "bad_file",
]
REFUSED_WORDS: dict[str, str] = {
    "invalid_field": "A field isn't one this connection takes, or isn't valid.",
    "address_refused": (
        "INCEPTIQ won't connect to that host: it's private, one of ours, or not"
        " allowed for databases."
    ),
    "auth_refused": "The database refused that user or password.",
    "role_can_write": "That user can change data: connect a read-only user.",
    "tls_failed": "The encrypted connection failed, or its certificate didn't check.",
    "unreachable": "The database didn't answer.",
    "bad_file": "That file isn't a database INCEPTIQ can read.",
}


class CredentialsProblem(Problem):
    """A refused credentials form (ADR 0013 §2): nothing was stored."""

    reason: RefusedReason
    code: str | None = None
    """For ``address_refused``: why, such as ``private``, ``metadata`` or ``tls_off``;
    for ``bad_file``: what's wrong with the file, as the plugin says it. A code the
    web words, never the server's text."""
    privileges: list[str]
    """For ``role_can_write``: the kinds of write privilege found."""


CREDENTIALS_REFUSED: dict[int | str, dict[str, object]] = {
    422: {"model": CredentialsProblem, "description": "Refused; nothing was stored"}
}


class FollowRefusedProblem(Problem):
    """``create_cr``'s 409: Change this refused (ADR 0015 §2, ``type``
    ``not_followable``, with ``reason`` and ``cr``), or no connection (``about:blank``,
    neither set)."""

    reason: RefusalReason | None = None
    cr: CrId | None = None
    """The CR to open: the follow-up holding the parent, its replacer, or the parent."""


FOLLOW_REFUSED: dict[int | str, dict[str, object]] = {
    409: {"model": FollowRefusedProblem, "description": "Change this refused"},
    422: {"model": Problem, "description": "Not one of this project's requests"},
}


RECONNECT_NEEDED = "reconnect_needed"
STALE_SNAPSHOT = "stale_snapshot"
NOT_HELD = "simulation_not_held"
FILTER_REFUSED = "filter_refused"


def problem(
    request: Request,
    status: int,
    detail: str,
    fields: Sequence[tuple[str, str]] = (),
    headers: Mapping[str, str] | None = None,
    extra: Mapping[str, str | list[str]] | None = None,
) -> JSONResponse:
    """A problem response. ``fields`` are ``(field, message)`` pairs, never values;
    ``extra`` sets ``type`` or adds extension members (RFC 9457 §3.2), such as a login
    URL."""
    body = Problem(
        type="about:blank",
        title="Invalid input" if status == 422 else HTTPStatus(status).phrase,
        status=status,
        detail=detail,
        instance=request.url.path,
        errors=[
            FieldProblem(field=field, message=message) for field, message in fields
        ],
    )
    return JSONResponse(
        body.model_dump() | dict(extra or {}),
        status_code=status,
        media_type=MEDIA_TYPE,
        headers=headers,
    )


def _loc(error: Mapping[str, object]) -> Sequence[object]:
    loc = error.get("loc")
    return cast("Sequence[object]", loc) if isinstance(loc, (list, tuple)) else ()


def _field(loc: Sequence[object]) -> str:
    parts = [str(part) for part in loc]
    return ".".join(parts[1:] if parts[:1] == ["body"] else parts) or "<root>"


async def _invalid(request: Request, exc: Exception) -> JSONResponse:
    errors: Sequence[Mapping[str, object]] = (
        exc.errors() if isinstance(exc, RequestValidationError) else []
    )
    fields = [(_field(_loc(error)), str(error.get("msg", ""))) for error in errors]
    detail = "; ".join(f"{field}: {message}" for field, message in fields)
    return problem(request, 422, detail or "invalid request", fields)


async def _http(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, HTTPException):  # pragma: no cover - registered for it alone
        raise exc
    return problem(request, exc.status_code, str(exc.detail), headers=exc.headers)


async def _reconnect(request: Request, exc: Exception) -> JSONResponse:
    detail = "The connection's authorization has ended: an admin must reconnect it"
    return problem(request, 409, detail, extra={"type": RECONNECT_NEEDED})


async def _filter_refused(request: Request, exc: Exception) -> JSONResponse:
    return problem(request, 422, str(exc), extra={"type": FILTER_REFUSED})


async def _credentials_refused(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, CredentialsRefused):  # pragma: no cover - registered for it
        raise exc
    fields = [(name, "not a field of this connection") for name in exc.fields]
    return problem(
        request,
        422,
        REFUSED_WORDS[exc.reason],
        fields,
        extra={"type": "credentials_refused", "reason": exc.reason}
        | ({"code": exc.code} if exc.code else {})
        | {"privileges": list(exc.privileges)},
    )


async def _unknown_parent(request: Request, exc: Exception) -> JSONResponse:
    """Change this on a CR that isn't this project's (ADR 0015 §2)."""
    return problem(request, 422, str(exc), extra={"type": "unknown_parent"})


async def _unfollowable(request: Request, exc: Exception) -> JSONResponse:
    """Change this refused (ADR 0015 §2): the code and the CR to open, so the web never
    reads the words."""
    if not isinstance(exc, NotFollowableError):  # pragma: no cover - registered for it
        raise exc
    refused = exc.refused
    return problem(
        request,
        409,
        refused.text,
        extra={"type": "not_followable", "reason": refused.reason, "cr": refused.cr},
    )


async def _stale(request: Request, exc: Exception) -> JSONResponse:
    """ADR 0015 §3: Approve (and the stage) wait for Run again."""
    return problem(request, 409, str(exc), extra={"type": STALE_SNAPSHOT})


async def _not_held(request: Request, exc: Exception) -> JSONResponse:
    """CR-1061: nothing is approved from a simulation that didn't hold."""
    return problem(request, 409, str(exc), extra={"type": NOT_HELD})


async def _transition(request: Request, exc: Exception) -> JSONResponse:
    return problem(request, 409, str(exc))


async def _unrunnable(request: Request, exc: Exception) -> JSONResponse:
    return problem(request, 422, str(exc))


async def _no_project(request: Request, exc: Exception) -> JSONResponse:
    return problem(request, 404, "No such project")


def install(app: FastAPI) -> None:
    """Answer every error a route raises as a problem; validation errors never show
    their inputs, and nothing shows a token."""
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(HTTPException, _http)
    app.add_exception_handler(ReconnectNeeded, _reconnect)
    app.add_exception_handler(InvalidFilter, _filter_refused)
    app.add_exception_handler(CredentialsRefused, _credentials_refused)
    app.add_exception_handler(ProjectAccessError, _no_project)
    app.add_exception_handler(TransitionError, _transition)
    app.add_exception_handler(StaleSnapshot, _stale)
    app.add_exception_handler(SimulationNotHeld, _not_held)
    app.add_exception_handler(UnknownParentError, _unknown_parent)
    app.add_exception_handler(NotFollowableError, _unfollowable)
    for refused in (NoPolicyError, RuleError, UnknownExampleError):
        app.add_exception_handler(refused, _unrunnable)
