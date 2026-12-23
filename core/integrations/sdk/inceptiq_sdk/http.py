"""The plugins' only HTTP client (ADR 0002 §5): httpx and tenacity behind one class.

It verifies TLS and never follows a redirect: a 3xx raises ``UpstreamError``. It retries
request errors, 429, 502-504, and a 403 that carries ``Retry-After`` or
``x-ratelimit-remaining: 0``. The wait is ``Retry-After``; else, at the primary limit
(``x-ratelimit-remaining: 0``), ``x-ratelimit-reset`` minus now; else exponential with
jitter, and at least a minute for a 429 or 403 (a secondary limit). Some servers send
``x-ratelimit-reset`` on every response, so it counts only at the limit. A
wait longer than ``max_wait`` raises ``RateLimited`` at once rather than sleeping.

A request's ``accept`` lists statuses returned rather than raised, checked before the
retry rules: a token endpoint's 4xx refusal, which the plugin reads itself.

A request's ``tokens`` (core's ``TokenSource``) sends the user's bearer token; on a 401
it asks once for a new one (``rejected=``) and retries once. ``token_client`` is the
client for a token endpoint: one attempt, ``TOKEN_TIMEOUT_S``, because a code or a
rotating refresh token works once.

Errors never quote a response body or a query string: either may carry data or a token.
"""

import asyncio
import json
import time
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from types import TracebackType
from typing import Self

import httpx
from pydantic import BaseModel, JsonValue, SecretStr
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from inceptiq_sdk.connect import TOKEN_TIMEOUT_S, TokenSource
from inceptiq_sdk.errors import AuthError, PluginError, RateLimited, UpstreamError
from inceptiq_sdk.records import parse

RETRY_STATUSES = frozenset({429, 502, 503, 504})
SECONDARY_LIMIT_WAIT_S = 60.0
"""The least wait for a 429 or 403 without ``Retry-After``: a secondary rate limit."""


@dataclass(frozen=True)
class Response:
    """A response. ``headers`` keys are lower case; repeated headers are joined."""

    status: int
    headers: Mapping[str, str]
    content: bytes

    def json(self) -> JsonValue:
        """The body as JSON.

        Raises:
            UpstreamError: The body isn't JSON.
        """
        try:
            parsed: JsonValue = json.loads(self.content)
        except ValueError:
            msg = f"the {self.status} response isn't JSON"
            raise UpstreamError(self.status, msg) from None
        return parsed

    def model[T: BaseModel](self, model: type[T], what: str) -> T:
        """The body as ``model``.

        Raises:
            UpstreamError: With this status: the body isn't JSON, or isn't ``model``.
        """
        return parse(model.model_validate, self.json(), what, status=self.status)


@dataclass(frozen=True)
class _Body:
    """A request's body: JSON, or a form."""

    json: JsonValue = None
    form: Mapping[str, str] | None = None


class _RetryError(Exception):
    """Retry after ``wait`` seconds (``None``: back off, for at least ``floor``); raise
    ``error`` when out of attempts."""

    def __init__(
        self, error: PluginError, wait: float | None, floor: float = 0.0
    ) -> None:
        super().__init__(str(error))
        self.error = error
        self.wait = wait
        self.floor = floor


async def _sleep(seconds: float) -> None:
    """The retry sleep. A module function, so tests can replace it."""
    await asyncio.sleep(seconds)


def _retry_after(value: str) -> float | None:
    """``Retry-After`` as seconds, or as an HTTP date."""
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except ValueError:
        return None


def _header_wait(headers: Mapping[str, str]) -> float | None:
    """Seconds the server asked us to wait: ``Retry-After``, or at the primary limit,
    until ``x-ratelimit-reset``. ``None`` if it didn't say."""
    if retry_after := headers.get("retry-after"):
        return _retry_after(retry_after)
    reset = headers.get("x-ratelimit-reset")
    if headers.get("x-ratelimit-remaining") != "0" or not reset:
        return None
    try:
        return max(0.0, float(reset) - time.time())
    except ValueError:
        return None


def _rate_limited_403(response: Response) -> bool:
    headers = response.headers
    return response.status == 403 and (
        "retry-after" in headers or headers.get("x-ratelimit-remaining") == "0"
    )


def _bearer(headers: Mapping[str, str] | None, token: SecretStr) -> dict[str, str]:
    return dict(headers or {}) | {"Authorization": f"Bearer {token.get_secret_value()}"}


class HttpClient:
    """An HTTP client for one service.

    Args:
        base_url: The service's root; request URLs are relative to it.
        headers: Sent with every request.
        timeout: Seconds per attempt.
        max_attempts: Attempts per request, the first included.
        max_wait: The longest wait worth sleeping for; a longer one raises.
        transport: For tests: an ``httpx.MockTransport``.
    """

    def __init__(
        self,
        base_url: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float = 30.0,
        max_attempts: int = 4,
        max_wait: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers=dict(headers or {}),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )
        self._max_attempts = max_attempts
        self._max_wait = max_wait

    def _check(
        self, method: str, response: Response, path: str, accept: Collection[int]
    ) -> Response:
        status = response.status
        if status in accept:
            return response
        if status == 401:
            msg = f"{method} {path} was refused: 401"
            raise AuthError(msg)
        msg = f"{method} {path} returned {status}"
        if status in RETRY_STATUSES or _rate_limited_403(response):
            wait = _header_wait(response.headers)
            limited = status in {403, 429}
            floor = SECONDARY_LIMIT_WAIT_S if limited and wait is None else 0.0
            soonest = floor if wait is None else wait
            if soonest > self._max_wait:
                raise RateLimited(soonest)
            error = RateLimited(soonest) if limited else UpstreamError(status, msg)
            raise _RetryError(error, wait, floor)
        if status >= 300:  # redirects are never followed, so a 3xx is an error too
            raise UpstreamError(status, msg)
        return response

    async def _once(
        self,
        method: str,
        url: str,
        params: Mapping[str, str | int] | None,
        body: _Body,
        headers: Mapping[str, str] | None,
        accept: Collection[int],
    ) -> Response:
        path = url.partition("?")[0]
        try:
            raw = await self._client.request(
                method,
                url,
                params=params,
                json=body.json,
                data=body.form,
                headers=headers,
            )
        except httpx.RequestError as exc:
            msg = f"{method} {path} failed: {type(exc).__name__}"
            raise _RetryError(UpstreamError(None, msg), None) from None
        response = Response(
            status=raw.status_code,
            headers={key.lower(): value for key, value in raw.headers.items()},
            content=raw.content,
        )
        return self._check(method, response, path, accept)

    def _wait(self, state: RetryCallState) -> float:
        error = state.outcome.exception() if state.outcome else None
        if not isinstance(error, _RetryError):
            return 0.0
        if error.wait is not None:
            return error.wait
        backoff = wait_exponential_jitter(initial=1, max=self._max_wait)(state)
        return max(error.floor, backoff)

    async def _send(
        self,
        method: str,
        url: str,
        params: Mapping[str, str | int] | None,
        body: _Body,
        headers: Mapping[str, str] | None,
        accept: Collection[int],
    ) -> Response:
        retrying = AsyncRetrying(
            sleep=_sleep,
            stop=stop_after_attempt(self._max_attempts),
            wait=self._wait,
            retry=retry_if_exception_type(_RetryError),
            reraise=True,
        )
        try:
            return await retrying(
                self._once, method, url, params, body, headers, accept
            )
        except _RetryError as exc:
            raise exc.error from None

    async def request(  # noqa: PLR0913 - keyword-only request options
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        json: JsonValue = None,
        form: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        accept: Collection[int] = (),
        tokens: TokenSource | None = None,
    ) -> Response:
        """Send one request, retrying as the module docstring says. A status in
        ``accept`` is returned as it is, never raised or retried. ``tokens`` sends
        the user's bearer token, and after a 401 asks once for a new one. ``form``
        sends a form-encoded body instead of ``json`` (a token endpoint that takes
        only forms).

        Raises:
            AuthError: 401 (with ``tokens``: twice, the second with a new token).
            RateLimited: Rate limited past ``max_wait``, or on every attempt.
            UpstreamError: A 3xx, any other 4xx or 5xx, or no response on every
                attempt.
        """
        body = _Body(json, form)
        if tokens is None:
            return await self._send(method, url, params, body, headers, accept)
        token = await tokens()
        try:
            return await self._send(
                method, url, params, body, _bearer(headers, token), accept
            )
        except AuthError:
            fresh = await tokens(rejected=token)
            return await self._send(
                method, url, params, body, _bearer(headers, fresh), accept
            )

    async def aclose(self) -> None:
        """Close the connection pool."""
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        _kind: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        await self.aclose()


def token_client(
    base_url: str, *, headers: Mapping[str, str] | None = None
) -> HttpClient:
    """A client for a token endpoint: one attempt, ``TOKEN_TIMEOUT_S``. A code or a
    rotating refresh token works once, so a retry after a lost reply would burn it."""
    return HttpClient(
        base_url, headers=headers, max_attempts=1, timeout=TOKEN_TIMEOUT_S
    )
