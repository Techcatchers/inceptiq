"""Errors a plugin raises (ADR 0001 §2). Plugins don't log: they raise, and core logs."""

import re

from pydantic import ValidationError

_CODE = re.compile(r"[a-z][a-z_]{0,31}")


class PluginError(Exception):
    """Base class for every error the SDK or a plugin raises."""


class PluginContractError(PluginError):
    """The plugin breaks the SDK contract: a bad manifest or a verb mismatch."""


class ConfigError(PluginError):
    """The connection's config or credentials are invalid.

    Args:
        fields: The fields at fault, by name (never their values), when known.
    """

    def __init__(
        self, message: str = "invalid config", *, fields: tuple[str, ...] = ()
    ) -> None:
        super().__init__(message)
        self.fields = fields


class ModeNotSupported(PluginError):
    """The plugin doesn't offer the requested mode (yet)."""


class VerbNotSupported(PluginError):
    """The verb isn't declared in the manifest, so the connection doesn't offer it."""


class AuthError(PluginError):
    """The source system rejected the credentials."""


class RateLimited(PluginError):
    """The source system asked us to slow down.

    Args:
        retry_after: Seconds to wait before retrying, if the system said.
    """

    def __init__(
        self, retry_after: float | None, message: str = "rate limited"
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class UpstreamError(PluginError):
    """The source system answered with an error or a payload we can't read, or didn't
    answer at all.

    Args:
        status: The HTTP status, or ``None`` when there is none to report: no response
            arrived, or a pure mapping found the payload unreadable.
        reason: A short code the plugin chose, for core to show as a sync's error,
            such as ``needs_workspace_admin``; ``None``: a plain upstream error.
    """

    def __init__(
        self,
        status: int | None,
        message: str = "upstream error",
        *,
        reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.reason = reason


class InvalidFilter(PluginError):
    """The system refused a ticket filter (ADR 0011 §4). Unlike every other error, its
    message is the system's own words about the filter, for the admin who wrote it:
    shown to them, never logged."""


class ConnectRefused(PluginError):
    """``Plugin.verify_credentials`` refused the credentials (ADR 0013 §2). ``reason``
    is a fixed code core shows in its own words; the message is never shown or logged,
    since a server's words may quote its host.

    Args:
        reason: ``auth_refused``, ``role_can_write``, ``tls_failed``, ``unreachable``
            or ``bad_file``.
        privileges: For ``role_can_write``, the kinds of write privilege found (such
            as ``INSERT``), never an object's name.
        code: A short code the plugin chose, for the web to word (``bad_file``
            names what's wrong with the file); never the server's text, so it must
            be lowercase letters and underscores.
    """

    REASONS = frozenset(
        {"auth_refused", "role_can_write", "tls_failed", "unreachable", "bad_file"}
    )

    def __init__(
        self,
        reason: str,
        message: str = "connect refused",
        *,
        privileges: tuple[str, ...] = (),
        code: str | None = None,
    ) -> None:
        if reason not in self.REASONS:
            msg = f"unknown reason {reason!r}"
            raise ValueError(msg)
        if code is not None and not _CODE.fullmatch(code):
            msg = "a code is lowercase letters and underscores, at most 32"
            raise ValueError(msg)
        super().__init__(message)
        self.reason = reason
        self.privileges = privileges
        self.code = code


class QueryRefused(PluginError):
    """A ``RowQuery`` refused before any SQL was sent (ADR 0013 §3): ``schema_changed``
    when it names a table or column the live catalog doesn't list, ``invalid_query``
    when it can't be built (an unsupported column, a value that isn't the column's
    type). The message names no identifier or value."""

    def __init__(self, reason: str, message: str = "query refused") -> None:
        super().__init__(message)
        self.reason = reason


class DatabaseError(UpstreamError):
    """A database driver failed (``inceptiq_sdk.sql``). The driver's message is
    dropped, since it may quote a host, a user or a value.

    Args:
        code: The driver's error code (an SQLSTATE, an error number or an error
            name), for the plugin to map; ``None`` when it gave none, as when the
            server never answered.
        tls: The failure was the TLS handshake or its certificate check.
        auth: The server refused the user or password.
    """

    def __init__(
        self,
        code: str | None,
        message: str = "database error",
        *,
        tls: bool = False,
        auth: bool = False,
    ) -> None:
        super().__init__(None, message)
        self.code = code
        self.tls = tls
        self.auth = auth


class FixtureMissing(PluginError):
    """A recorded payload is missing or empty."""


def fields_of(exc: ValidationError) -> tuple[str, ...]:
    """The top-level fields a validation error names, in order, without values."""
    names = (str(error["loc"][0]) for error in exc.errors() if error["loc"])
    return tuple(dict.fromkeys(names))


def describe(exc: ValidationError) -> str:
    """Summarise a validation error as ``field: message`` pairs, without input values.

    Input values are left out so a credential can never reach a log or an error message.
    """
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or '<root>'}: {error['msg']}"
        for error in exc.errors(include_input=False, include_url=False)
    )
