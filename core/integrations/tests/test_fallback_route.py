"""A credentials route beside OAuth (ADR 0019 §1), with a fake plugin and no database:
the form is accepted for a fallback plugin, and a stored row opens by the route it
used (``details`` set: its secrets; null: core's token source)."""

import tomllib
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from core.db.rows import ConnectionDetails, ConnectionRow, IntegrationScope
from core.integrations import credentials, service
from core.integrations.connect_flow import Stored
from inceptiq_sdk import Manifest

TOY = Path(__file__).parents[1] / "sdk" / "tests" / "iq_toy" / "inceptiq-plugin.toml"


def manifest(**auth: str) -> Manifest:
    return Manifest.model_validate(tomllib.loads(TOY.read_text()) | auth)


class Plugins:
    """The registry's calls these paths make, recording each open."""

    def __init__(self, found: Manifest) -> None:
        self._manifest = found
        self.opened: list[dict[str, object]] = []

    def manifests(self) -> list[Manifest]:
        return [self._manifest]

    def modes(self) -> dict[str, str]:
        return {self._manifest.id: "live"}

    def connection_keys(self, _plugin_id: str) -> tuple[frozenset[str], frozenset[str]]:
        return frozenset({"organization"}), frozenset({"pat"})

    async def connection(self, plugin_id: str, **kwargs: object) -> object:
        self.opened.append(kwargs)
        return object()


def row(details: ConnectionDetails | None) -> ConnectionRow:
    return ConnectionRow(
        id=uuid.uuid7(),
        org_id=uuid.uuid7(),
        project_id=uuid.uuid7(),
        plugin_id="toy",
        plugin_version="0.1.0",
        external_id="u-ada",
        account="ada",
        config={"organization": "kestrel"} if details else {},
        scopes=[],
        manage_url=None,
        health=None,
        health_detail="",
        checked_at=None,
        resources=None,
        resources_at=None,
        created_by="ada",
        created_at=datetime.now(UTC),
        tenant=None,
        reconnect_requested_by=None,
        reconnect_requested_at=None,
        scope=IntegrationScope(),
        enabled=True,
        sync={},
        details=details,
    )


FALLBACK = manifest(auth="oauth2", fallback_auth="api_key")
FORM = credentials.Form({"organization": "kestrel"}, {"pat": SecretStr("p")})


def test_the_form_is_taken_for_a_fallback_plugin_and_refused_for_oauth_alone() -> None:
    credentials._check_fields(Plugins(FALLBACK), "toy", FORM)  # type: ignore[arg-type]
    with pytest.raises(credentials.NotCredentials):
        credentials._check_fields(Plugins(manifest(auth="oauth2")), "toy", FORM)  # type: ignore[arg-type]
    bad = credentials.Form({"address": "1.2.3.4"}, {})
    with pytest.raises(credentials.CredentialsRefused):
        credentials._check_fields(Plugins(FALLBACK), "toy", bad)  # type: ignore[arg-type]


@pytest.mark.anyio
async def test_a_row_opens_by_the_route_it_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read_secrets(_session: object, _id: object) -> dict[str, SecretStr]:
        return {"pat": SecretStr("p")}

    async def no_file(_session: object, _id: object) -> None:
        return None

    @asynccontextmanager
    async def sessions() -> AsyncGenerator[object]:
        yield object()

    monkeypatch.setattr(service.repo, "read_secrets", read_secrets)
    monkeypatch.setattr(service.repo, "db_file_sha", no_file)
    plugins = Plugins(FALLBACK)
    await service.open_connection(plugins, row(ConnectionDetails()), sessions=sessions)  # type: ignore[arg-type]
    await service.open_connection(plugins, row(None), sessions=sessions)  # type: ignore[arg-type]
    pat, oauth = plugins.opened
    stored = pat["stored"]
    assert isinstance(stored, Stored)
    assert stored.secrets["pat"].get_secret_value() == "p"
    assert pat.get("tokens") is None
    assert pat["config"] == {"organization": "kestrel"}  # no host: never pinned
    assert oauth["tokens"] is not None
    assert "stored" not in oauth
    # details on a plugin that takes no credentials never open its stored secrets
    alone = Plugins(manifest(auth="oauth2"))
    await service.open_connection(alone, row(ConnectionDetails()), sessions=sessions)  # type: ignore[arg-type]
    (opened,) = alone.opened
    assert opened["tokens"] is not None
    assert "stored" not in opened
