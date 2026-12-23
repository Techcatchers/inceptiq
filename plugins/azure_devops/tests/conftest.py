"""Fixtures for the Azure DevOps plugin's tests: a synthetic Azure DevOps and Entra
behind a mock transport (``fake.py``), the core DB fixtures, and the API built on the
test's transaction."""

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
from plugins.azure_devops.tests.fake import CLIENT_ID, CLIENT_SECRET, FakeAzureDevops

__all__ = ["api", "committed", "db", "db_url"]
# The package's ``plugin`` attribute shadows nothing here, but import the modules
# themselves, as GitHub's tests do.
MODULES = [
    importlib.import_module("iq_azure_devops.azure_devops"),
    importlib.import_module("inceptiq_sdk.http"),  # its token_client
]
ENV = {
    "IQ_PLUGINS_ENABLED": "azure_devops",
    "IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID": CLIENT_ID,
    "IQ_PLUGIN_AZURE_DEVOPS_CLIENT_SECRET": CLIENT_SECRET,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def ado(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[FakeAzureDevops]:
    """Every HttpClient the plugin makes talks to the fake, and the plugin is enabled
    in env. Unit tests also block the network; integration tests can't, because the
    database driver resolves its host in Python."""
    if request.node.get_closest_marker("integration") is None:
        block_network(monkeypatch)
    fake = FakeAzureDevops()

    def route(request: httpx.Request) -> httpx.Response:
        return fake.handle(request)

    client = functools.partial(HttpClient, transport=httpx.MockTransport(route))
    for module in MODULES:
        monkeypatch.setattr(module, "HttpClient", client)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    yield fake
    assert fake.strays == [], "the plugin sent a request it must never send"
