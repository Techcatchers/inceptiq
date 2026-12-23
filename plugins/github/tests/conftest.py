"""Fixtures for the GitHub plugin's tests: a synthetic GitHub behind a mock transport
(``fake.py``), the core DB fixtures, and the API built on the test's transaction."""

import functools
import importlib
import os
from collections.abc import Iterator

import httpx
import pytest

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://inceptiq:inceptiq@localhost:5432/inceptiq"
)
os.environ.setdefault("IQ_PUBLIC_URL", "http://localhost:3000")

from core.api.tests.conftest import api
from core.db.testing import committed, db, db_url
from inceptiq_sdk.http import HttpClient
from inceptiq_sdk.testkit import block_network
from plugins.github.tests.fake import APP_SLUG, CLIENT_ID, CLIENT_SECRET, FakeGithub

__all__ = ["api", "committed", "db", "db_url"]
# The package's ``plugin`` attribute is the entry-point object, which shadows the
# module of the same name; import the modules themselves.
MODULES = [
    *(importlib.import_module(f"iq_github.{name}") for name in ("github", "oauth")),
    importlib.import_module("inceptiq_sdk.http"),  # its token_client
]
ENV = {
    "IQ_PLUGINS_ENABLED": "github",
    "IQ_PLUGIN_GITHUB_APP_SLUG": APP_SLUG,
    "IQ_PLUGIN_GITHUB_CLIENT_ID": CLIENT_ID,
    "IQ_PLUGIN_GITHUB_CLIENT_SECRET": CLIENT_SECRET,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def github(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[FakeGithub]:
    """Every HttpClient the plugin makes talks to the fake, and github is enabled in
    env. Unit tests also block the network; integration tests can't, because the
    database driver resolves its host in Python."""
    if request.node.get_closest_marker("integration") is None:
        block_network(monkeypatch)
    fake = FakeGithub()

    def route(request: httpx.Request) -> httpx.Response:
        return fake.handle(request)  # looked up per request, so a test can swap it

    client = functools.partial(HttpClient, transport=httpx.MockTransport(route))
    for module in MODULES:
        monkeypatch.setattr(module, "HttpClient", client)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    yield fake
    assert fake.strays == [], "the plugin sent a request it must never send"
