"""What reaches the logs (PRD 16 §2 and §5): no query strings, no raw paths, no
locals in tracebacks. Unit tests: no database."""

from collections.abc import AsyncIterator

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from structlog.testing import capture_logs

from core.api.auth.tests.support import settings
from core.api.main import create_app
from core.logging import configure_logging, get_logger
from core.settings import Settings

pytestmark = pytest.mark.anyio


@pytest.fixture
async def http(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "[]")
    app = create_app(settings())
    async with LifespanManager(app) as manager:
        transport = ASGITransport(app=manager.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def test_requests_log_the_route_template_never_the_query(
    http: AsyncClient,
) -> None:
    with capture_logs() as logs:
        await http.get("/api/integrations", params={"code": "one-time-code"})
        await http.get("/api/nowhere/secret-path", params={"state": "s3cret"})
        await http.get("/api/health")
    lines = [line for line in logs if line["event"] == "http.response"]
    assert [(line["http"], line["outcome"]) for line in lines] == [
        ({"method": "GET", "route": "/api/integrations", "status": 200}, "ok"),
        ({"method": "GET", "route": "<unmatched>", "status": 404}, "error"),
    ]  # the health probe logs at DEBUG, below the INFO default
    text = str(logs)
    for leak in ("one-time-code", "secret-path", "s3cret"):
        assert leak not in text
    assert all(isinstance(line["duration_ms"], int) for line in lines)


def test_console_tracebacks_never_show_locals(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(json_format=False)

    def fail() -> None:
        local_token = "tok_local_secret"
        raise RuntimeError(len(local_token))

    try:
        fail()
    except RuntimeError:
        get_logger("test").error("test.failed", exc_info=True)
    output = capsys.readouterr().out
    assert "in fail" in output
    assert "tok_local_secret" not in output


@pytest.mark.parametrize(
    ("value", "origin"),
    [
        ("http://localhost:3000", "http://localhost:3000"),
        ("https://app.example.com/", "https://app.example.com"),
        ("http://[::1]:8080", "http://[::1]:8080"),
    ],
)
def test_the_public_url_is_an_origin(
    monkeypatch: pytest.MonkeyPatch, value: str, origin: str
) -> None:
    monkeypatch.setenv("IQ_PUBLIC_URL", value)
    assert Settings().public_url == origin


@pytest.mark.parametrize(
    "value",
    [
        "ftp://example.com",
        "localhost:3000",
        "http://",
        "http://example.com/app",
        "http://example.com?x=1",
        "http://example.com#top",
        "http://user@example.com",
        "http://user:pw@example.com",
        "http://example.com:99999",
        "http://[::1",
    ],
)
def test_anything_but_an_origin_fails_boot(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("IQ_PUBLIC_URL", value)
    with pytest.raises(ValueError, match="must be an http\\(s\\) origin"):
        Settings()
