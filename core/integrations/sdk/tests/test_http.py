from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
import time_machine
from pydantic import BaseModel, ConfigDict

import inceptiq_sdk.http as http_module
from inceptiq_sdk import AuthError, RateLimited, UpstreamError
from inceptiq_sdk.http import HttpClient
from inceptiq_sdk.records import parse

pytestmark = pytest.mark.anyio
NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
type Reply = httpx.Response | Exception


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the retry waits instead of sleeping them."""
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(http_module, "_sleep", sleep)
    return waits


@pytest.fixture
def frozen() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def client(
    replies: list[Reply],
    seen: list[httpx.Request],
    *,
    max_attempts: int = 4,
    max_wait: float = 60.0,
) -> HttpClient:
    """A client whose server gives ``replies`` in order."""

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    return HttpClient(
        "https://api.example.test",
        headers={"User-Agent": "test"},
        transport=httpx.MockTransport(handle),
        max_attempts=max_attempts,
        max_wait=max_wait,
    )


def status(code: int, **headers: str) -> httpx.Response:
    return httpx.Response(code, headers=headers, json={"ok": code < 400})


async def test_a_success_is_returned_with_lower_case_headers(
    slept: list[float],
) -> None:
    seen: list[httpx.Request] = []
    http = client([httpx.Response(200, headers={"X-Thing": "1"}, json=[1])], seen)
    response = await http.request("GET", "/things", params={"page": 2})
    assert (response.status, response.headers["x-thing"], response.json()) == (
        200,
        "1",
        [1],
    )
    assert str(seen[0].url) == "https://api.example.test/things?page=2"
    assert seen[0].headers["user-agent"] == "test"
    assert slept == []
    await http.aclose()


async def test_a_form_body_is_sent_form_encoded(slept: list[float]) -> None:
    """A token endpoint that takes forms only (ADR 0019 §3)."""
    seen: list[httpx.Request] = []
    http = client([status(200)], seen)
    await http.request("POST", "/token", form={"grant_type": "code", "code": "a b"})
    assert seen[0].headers["content-type"] == "application/x-www-form-urlencoded"
    assert seen[0].content == b"grant_type=code&code=a+b"
    await http.aclose()


@pytest.mark.parametrize("code", [502, 503, 504])
async def test_gateway_errors_are_retried_with_backoff(
    slept: list[float], code: int
) -> None:
    seen: list[httpx.Request] = []
    http = client([status(code), status(code), status(200)], seen)
    assert (await http.request("GET", "/x")).status == 200
    assert len(seen) == 3
    assert len(slept) == 2
    assert all(0 < wait <= 60 for wait in slept)


async def test_retry_after_is_honoured(slept: list[float]) -> None:
    seen: list[httpx.Request] = []
    http = client([status(429, **{"Retry-After": "7"}), status(200)], seen)
    assert (await http.request("GET", "/x")).status == 200
    assert slept == [7.0]


@pytest.mark.usefixtures("frozen")
async def test_retry_after_as_a_date_is_honoured(slept: list[float]) -> None:
    later = format_datetime(NOW + timedelta(seconds=12), usegmt=True)
    http = client([status(503, **{"Retry-After": later}), status(200)], [])
    assert (await http.request("GET", "/x")).status == 200
    assert slept == [12.0]


@pytest.mark.usefixtures("frozen")
async def test_a_403_at_the_rate_limit_waits_for_the_reset(slept: list[float]) -> None:
    reset = str(int(NOW.timestamp()) + 30)
    limited = status(403, **{"x-ratelimit-remaining": "0", "x-ratelimit-reset": reset})
    http = client([limited, status(200)], [])
    assert (await http.request("GET", "/x")).status == 200
    assert slept == [30.0]


@pytest.mark.usefixtures("frozen")
async def test_a_wait_past_max_wait_raises_at_once(slept: list[float]) -> None:
    seen: list[httpx.Request] = []
    reset = str(int(NOW.timestamp()) + 3600)
    limited = status(403, **{"x-ratelimit-remaining": "0", "x-ratelimit-reset": reset})
    http = client([limited], seen, max_wait=60)
    with pytest.raises(RateLimited) as caught:
        await http.request("GET", "/x")
    assert caught.value.retry_after == 3600
    assert (len(seen), slept) == (1, [])


async def test_rate_limited_on_every_attempt_raises_rate_limited(
    slept: list[float],
) -> None:
    http = client([status(429, **{"Retry-After": "1"})] * 3, [], max_attempts=3)
    with pytest.raises(RateLimited) as caught:
        await http.request("GET", "/x")
    assert caught.value.retry_after == 1
    assert slept == [1.0, 1.0]


async def test_transport_errors_are_retried_then_raise_without_a_status(
    slept: list[float],
) -> None:
    failure = httpx.ConnectError("refused")
    http = client([failure, failure], [], max_attempts=2)
    with pytest.raises(UpstreamError, match="ConnectError") as caught:
        await http.request("GET", "/x")
    assert caught.value.status is None
    assert len(slept) == 1


@pytest.mark.parametrize(
    ("code", "error"),
    [
        (401, AuthError),
        (403, UpstreamError),
        (404, UpstreamError),
        (500, UpstreamError),
    ],
)
async def test_other_errors_raise_without_a_retry(
    slept: list[float], code: int, error: type[Exception]
) -> None:
    seen: list[httpx.Request] = []
    http = client([status(code)], seen)
    with pytest.raises(error):
        await http.request("GET", "/x?code=secret-code")
    assert (len(seen), slept) == (1, [])


async def test_errors_never_quote_the_query_or_the_body(slept: list[float]) -> None:
    body = httpx.Response(404, json={"token": "tok_leaky"})
    http = client([body], [])
    with pytest.raises(UpstreamError) as caught:
        await http.request("GET", "/x?code=secret-code")
    assert caught.value.status == 404
    assert "secret-code" not in str(caught.value)
    assert "tok_leaky" not in str(caught.value)


@pytest.mark.parametrize("code", [301, 302, 307])
async def test_redirects_raise_and_are_never_followed(
    slept: list[float], code: int
) -> None:
    """A renamed repository answers 301; following it would leave the base URL."""
    seen: list[httpx.Request] = []
    moved = httpx.Response(code, headers={"Location": "https://elsewhere.test/"})
    http = client([moved], seen)
    with pytest.raises(UpstreamError) as caught:
        await http.request("GET", "/x")
    assert (caught.value.status, len(seen), slept) == (code, 1, [])


@pytest.mark.usefixtures("frozen")
async def test_a_reset_header_below_the_limit_is_ignored(slept: list[float]) -> None:
    """Some servers send x-ratelimit-reset on every response: a 502 with quota left backs
    off briefly instead of waiting for the reset (or giving up)."""
    reset = str(int(NOW.timestamp()) + 1800)
    flaky = status(502, **{"x-ratelimit-remaining": "4999", "x-ratelimit-reset": reset})
    http = client([flaky, status(200)], [])
    assert (await http.request("GET", "/x")).status == 200
    assert len(slept) == 1
    assert 0 < slept[0] <= 60


async def test_a_secondary_limit_without_retry_after_waits_a_minute(
    slept: list[float],
) -> None:
    http = client([status(429), status(200)], [])
    assert (await http.request("GET", "/x")).status == 200
    assert slept == [60.0]


async def test_a_minute_past_max_wait_raises_at_once(slept: list[float]) -> None:
    seen: list[httpx.Request] = []
    http = client([status(429)], seen, max_wait=30)
    with pytest.raises(RateLimited) as caught:
        await http.request("GET", "/x")
    assert (caught.value.retry_after, len(seen), slept) == (60.0, 1, [])


async def test_any_request_error_is_retried(slept: list[float]) -> None:
    http = client([httpx.DecodingError("bad gzip"), status(200)], [])
    assert (await http.request("GET", "/x")).status == 200
    assert len(slept) == 1


async def test_a_body_that_isnt_json_raises_upstream_error() -> None:
    http = client([httpx.Response(200, content=b"<html>")], [])
    response = await http.request("GET", "/x")
    with pytest.raises(UpstreamError, match="isn't JSON"):
        response.json()


async def test_json_bodies_are_sent(slept: list[float]) -> None:
    seen: list[httpx.Request] = []
    http = client([status(201)], seen)
    await http.request("POST", "/x", json={"a": [1, "b"]})
    assert seen[0].content == b'{"a":[1,"b"]}'


async def test_an_accepted_status_is_returned_never_raised_or_retried(
    slept: list[float],
) -> None:
    seen: list[httpx.Request] = []
    pending = httpx.Response(400, json={"error": "authorization_pending"})
    http = client([pending, httpx.Response(401), httpx.Response(429)], seen)
    response = await http.request("POST", "/token", accept={400})
    assert (response.status, response.json()) == (
        400,
        {"error": "authorization_pending"},
    )
    refused = await http.request("POST", "/token", accept={401})
    assert refused.status == 401  # not AuthError: the caller decides
    limited = await http.request("POST", "/token", accept={429})
    assert limited.status == 429  # checked before the retry rules
    assert (len(seen), slept) == (3, [])
    await http.aclose()


class _Token(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    token: str


async def test_a_body_is_read_as_a_model_or_an_upstream_error_quoting_nothing(
    slept: list[float],
) -> None:
    seen: list[httpx.Request] = []
    replies: list[Reply] = [
        httpx.Response(201, json={"token": "t-1"}),
        httpx.Response(201, json={"token": 7, "note": "s3cret"}),
        httpx.Response(200, content=b"not json s3cret"),
    ]
    async with client(replies, seen) as http:
        assert (await http.request("POST", "/t")).model(_Token, "token").token == "t-1"
        for _ in range(2):
            response = await http.request("POST", "/t")
            with pytest.raises(UpstreamError) as caught:
                response.model(_Token, "token")
            assert caught.value.status == response.status
            assert "s3cret" not in str(caught.value)
            assert caught.value.__cause__ is None
    with pytest.raises(RuntimeError, match="closed"):  # the context closed the pool
        await http.request("POST", "/t")


def test_parse_reads_a_payload_or_raises_without_a_status() -> None:
    assert parse(_Token.model_validate, {"token": "t"}, "token").token == "t"
    with pytest.raises(UpstreamError, match="unexpected token payload") as caught:
        parse(_Token.model_validate, {"token": None}, "token")
    assert caught.value.status is None
