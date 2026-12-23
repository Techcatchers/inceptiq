"""Fixtures for the Jira plugin's tests: a synthetic Atlassian behind a mock transport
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
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")  # not the stack's db 0

from core import llm
from core.api.tests.conftest import api
from core.db.testing import db, db_url
from inceptiq_sdk.http import HttpClient
from inceptiq_sdk.testkit import block_network
from plugins.jira.tests.fake import CLIENT_ID, CLIENT_SECRET, FakeJira

__all__ = ["api", "db", "db_url"]
for _name, _value in llm.stand_in_env().items():  # the app's boot builds every alias
    os.environ.setdefault(_name, _value)  # a stand-in that calls nothing
# The package's ``plugin`` attribute is the entry-point object; this is the module.
plugin_module = importlib.import_module("iq_jira.jira")
sdk_http = importlib.import_module("inceptiq_sdk.http")
ENV = {
    "IQ_PLUGINS_ENABLED": "jira",
    "IQ_PLUGIN_JIRA_CLIENT_ID": CLIENT_ID,
    "IQ_PLUGIN_JIRA_CLIENT_SECRET": CLIENT_SECRET,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def jira(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[FakeJira]:
    """Every HttpClient the plugin makes talks to the fake, and jira is enabled in env.
    Unit tests also block the network; integration tests can't, because the database
    driver resolves its host in Python."""
    if request.node.get_closest_marker("integration") is None:
        block_network(monkeypatch)
    fake = FakeJira()

    def route(request: httpx.Request) -> httpx.Response:
        return fake.handle(request)  # looked up per request, so a test can swap it

    client = functools.partial(HttpClient, transport=httpx.MockTransport(route))
    for module in (plugin_module, sdk_http):  # the SDK's for its token_client
        monkeypatch.setattr(module, "HttpClient", client)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    yield fake
    assert fake.strays == [], "the plugin sent a request it must never send"
