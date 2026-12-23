"""HTTP facade (PRD 13 §3): the only module that imports httpx. TLS is always verified.

Note: one-shot calls, no retries. Add tenacity retries with jitter (and Retry-After)
here when a caller needs them; the auth session check must stay fast and single-shot.
"""

from dataclasses import dataclass, field
from typing import cast

import httpx


@dataclass(frozen=True)
class HttpResult:
    status: int
    body: dict[str, object]
    set_cookies: list[str] = field(default_factory=list[str])


class HttpError(Exception):
    """The request didn't complete: DNS, connect, TLS or timeout."""


async def send(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    request_timeout: float = 10.0,
    json_body: object = None,
) -> HttpResult:
    """Send one request without following redirects, and return its JSON body.
    ``json_body``, when given, is sent as JSON."""
    try:
        async with httpx.AsyncClient(
            timeout=request_timeout, follow_redirects=False
        ) as client:
            response = await client.request(
                method, url, headers=headers, json=json_body
            )
    except httpx.HTTPError as exc:
        raise HttpError(str(exc)) from exc
    try:
        body: object = response.json()
    except ValueError:
        body = {}
    return HttpResult(
        status=response.status_code,
        body=cast("dict[str, object]", body) if isinstance(body, dict) else {},
        set_cookies=response.headers.get_list("set-cookie"),
    )
