"""Connecting by credentials through the API (ADR 0013 §2, §4, §5), against Postgres,
with the toy turned into a credentials plugin and a fake resolver: saving is the test,
nothing is stored on a refusal, and no host, user or password is ever answered or
logged."""

import asyncio
import importlib
import json
import socket
from collections.abc import Mapping
from importlib.metadata import EntryPoint
from typing import Any

import pytest
from httpx import AsyncClient, Response
from pydantic import SecretStr
from structlog.testing import capture_logs

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.testing import Sessions
from core.integrations.conftest import EditToy
from inceptiq_sdk import (
    AuthError,
    ConnectionConfig,
    ConnectRefused,
    ConnectResult,
    Credentials,
    Plugin,
    UploadSource,
)

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG: dict[str, object] = {"slug": "kestrel", "name": "Kestrel Co"}
FILE = b"TOYDB 1\x00" + b"\x00" * 92
"""A file the toy reads: it checks the header, as a real plugin would."""
PASSWORD = "pw-Secret-1"
HOSTS = {"db.example": "93.184.215.14", "lan.example": "10.0.0.5"}
CONFIG = {"host": "db.example", "port": 5432, "database": "erp", "user": "reader"}


class DbConfig(ConnectionConfig):
    host: str | None = None
    port: int | None = None
    database: str | None = None
    user: str | None = None
    tls: str = "verify"
    ca_pem: str | None = None
    address: str | None = None


class DbCredentials(Credentials):
    password: SecretStr | None = None


class Seen:
    """What the toy's ``verify_credentials`` and ``open`` were given."""

    def __init__(self) -> None:
        self.verified: list[tuple[DbConfig, str | None, bytes | None]] = []
        self.opened: list[tuple[str | None, str | None]] = []


async def verify(
    seen: Seen,
    config: DbConfig,
    credentials: DbCredentials,
    upload: UploadSource | None,
) -> ConnectResult:
    password = credentials.password.get_secret_value() if credentials.password else None
    content = await upload() if upload else None
    seen.verified.append((config, password, content))
    if content is not None and not content.startswith(FILE[:8]):
        raise ConnectRefused(
            "bad_file", "not a database: quoting the server", code="wal"
        )
    if config.user == "writer":
        raise ConnectRefused("role_can_write", privileges=("INSERT", "UPDATE"))
    if password != PASSWORD:
        raise AuthError("password authentication failed for user reader")
    where = f"{config.host}:{config.port}/{config.database}"
    return ConnectResult(
        server_version="Toy 1.2",
        warnings=["create_on_schema"],
        external_id=f"{config.user}@{where}",
        account=config.user or "file",
        tenant=where,
    )


@pytest.fixture
def seen(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> Seen:
    """The toy as a ``db_credentials`` plugin, enabled with nothing in env."""
    edit_toy("inceptiq-plugin.toml", 'auth = "api_key"', 'auth = "db_credentials"')
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_DB_ALLOWED_NETWORKS", "")
    toy: Any = importlib.import_module("iq_toy").ToyPlugin  # Any: installed per test
    record = Seen()
    honest_open: Any = toy.open

    async def verify_credentials(
        self: Plugin, config: Any, credentials: Any, *, upload: Any = None
    ) -> ConnectResult:
        """Check them."""
        return await verify(record, config, credentials, upload)

    async def opened(self: Plugin, config: Any, credentials: Any) -> Any:
        record.opened.append((config.address, credentials.password.get_secret_value()))
        return await honest_open(self, config, credentials)

    for name in ("begin_connect", "finish_connect", "refresh_tokens"):
        monkeypatch.setattr(toy, name, getattr(Plugin, name))
    monkeypatch.setattr(toy, "verify_credentials", verify_credentials)
    monkeypatch.setattr(toy, "open", opened)
    monkeypatch.setattr(toy, "config_model", DbConfig)
    monkeypatch.setattr(toy, "credentials_model", DbCredentials)
    monkeypatch.setattr(
        toy,
        "connection_fields",
        frozenset({"host", "port", "database", "user", "tls", "ca_pem", "address"}),
    )
    monkeypatch.setattr(toy, "connection_secrets", frozenset({"password"}))
    real = asyncio.BaseEventLoop.getaddrinfo

    async def getaddrinfo(
        self: asyncio.BaseEventLoop, host: str, port: int, **kwargs: Any
    ) -> Any:
        if host not in HOSTS:  # our own database's lookups stay real
            return await real(self, host, port, **kwargs)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (HOSTS[host], port))]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)
    return record


class Admin:
    def __init__(self, http: AsyncClient, ada: dict[str, str], pid: str) -> None:
        self.http, self.ada, self.pid = http, ada, pid

    async def save(
        self,
        config: Mapping[str, object] = CONFIG,
        secrets: Mapping[str, str] | None = None,
        file: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response:
        data = {
            "config": json.dumps(config),
            "secrets": json.dumps(
                {"password": PASSWORD} if secrets is None else secrets
            ),
        }
        files = {"file": ("erp.db", file, "application/octet-stream")} if file else None
        return await self.http.post(
            f"/api/projects/{self.pid}/connections/toy/credentials",
            data=data,
            files=files,
            headers=headers or self.ada,
        )

    async def rows(self, user: dict[str, str] | None = None) -> list[dict[str, Any]]:
        listed = f"/api/projects/{self.pid}/connections"
        return list((await self.http.get(listed, headers=user or self.ada)).json())


async def admin(api: Api) -> Admin:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    return Admin(http, ada, str(made.json()["id"]))


async def test_saving_tests_then_stores_the_connection_without_its_password(
    api: Api, db: Sessions, seen: Seen
) -> None:
    a = await admin(api)
    with capture_logs() as logs:
        saved = await a.save(CONFIG | {"ca_pem": "-----BEGIN CERTIFICATE-----"})
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert (body["health"], body["account"], body["tenant"]) == (
        "ok",
        "reader",
        "db.example:5432/erp",
    )
    assert PASSWORD not in saved.text
    assert "BEGIN CERTIFICATE" not in saved.text
    details = body["credentials"]
    assert details["config"] == CONFIG  # never the CA's contents or the address
    assert (details["ca_set"], details["server_version"], details["warnings"]) == (
        True,
        "Toy 1.2",
        ["create_on_schema"],
    )
    assert details["secrets_set"]["by"] == "ada"
    assert details["file"] is None
    (seen_by_val,) = await a.rows(await bearer(a.http, "val"))
    assert seen_by_val["credentials"] is None
    (config, password, _), *_ = seen.verified
    assert (config.address, password) == ("93.184.215.14", PASSWORD)
    assert seen.opened[-1] == ("93.184.215.14", PASSWORD)  # the health check
    async with db() as session:
        stored = await connections.read_secrets(session, body["id"])
        row = await connections.get_connection(session, body["project_id"], body["id"])
    assert stored["password"].get_secret_value() == PASSWORD
    assert row is not None
    assert "address" not in row.config  # pinned at each open, never stored
    text = json.dumps(logs, default=str)
    for leak in (PASSWORD, "db.example", "93.184.215.14", "reader"):
        assert leak not in text
    assert any(line["event"] == "plugin.connected" for line in logs)


type Case = tuple[Mapping[str, object], Mapping[str, str] | None, bytes | None]
REFUSALS: list[tuple[Case, str, dict[str, object]]] = [
    ((CONFIG | {"address": "1.2.3.4"}, None, None), "invalid_field", {}),
    ((CONFIG | {"colour": "teal"}, None, None), "invalid_field", {}),
    ((CONFIG, {"token": "x"}, None), "invalid_field", {}),
    ((CONFIG | {"port": "five"}, None, None), "invalid_field", {}),
    (
        (CONFIG | {"host": "lan.example"}, None, None),
        "address_refused",
        {"code": "private"},
    ),
    (
        (CONFIG | {"host": "169.254.169.254"}, None, None),
        "address_refused",
        {"code": "metadata"},
    ),
    ((CONFIG | {"tls": "off"}, None, None), "address_refused", {"code": "tls_off"}),
    ((CONFIG, {"password": "nope"}, None), "auth_refused", {}),
    (
        (CONFIG | {"user": "writer"}, None, None),
        "role_can_write",
        {"privileges": ["INSERT", "UPDATE"]},
    ),
    (({"database": "erp"}, None, b"not a database"), "bad_file", {"code": "wal"}),
]


@pytest.mark.parametrize(("case", "reason", "extra"), REFUSALS)
async def test_a_refusal_stores_nothing_and_never_quotes_the_server(
    api: Api, seen: Seen, case: Case, reason: str, extra: dict[str, object]
) -> None:
    a = await admin(api)
    with capture_logs() as logs:
        refused = await a.save(*case)
    assert refused.status_code == 422, refused.text
    problem = refused.json()
    assert (problem["type"], problem["reason"]) == ("credentials_refused", reason)
    for key, value in extra.items():
        assert problem[key] == value
    for leak in ("quoting the server", "authentication failed", "lan.example"):
        assert leak not in refused.text
    assert await a.rows() == []
    assert PASSWORD not in json.dumps(logs, default=str)
    refusals = [line for line in logs if line["event"] == "plugin.address_refused"]
    assert refusals == [] or refusals[0]["attrs"] == {"code": extra["code"]}


async def test_an_edit_keeps_a_blank_password_and_a_new_one_reopens(
    api: Api, seen: Seen
) -> None:
    a = await admin(api)
    first = (await a.save()).json()
    edited = await a.save(CONFIG | {"database": "erp2"}, {"password": ""})
    assert edited.status_code == 200, edited.text
    assert edited.json()["id"] == first["id"]
    assert seen.verified[-1][1] == PASSWORD  # the stored one, kept
    set_at = first["credentials"]["secrets_set"]["at"]
    assert edited.json()["credentials"]["secrets_set"]["at"] == set_at
    opened = len(seen.opened)
    refreshed = await a.http.post(
        f"/api/projects/{a.pid}/connections/{first['id']}/refresh", headers=a.ada
    )
    assert refreshed.status_code == 200
    assert len(seen.opened) == opened  # cached: nothing changed
    wrong = await a.save(secrets={"password": "changed"})
    assert wrong.json()["reason"] == "auth_refused"  # and the stored one stays
    moved = await a.save(CONFIG | {"port": 6543}, {"password": ""})
    assert moved.json()["reason"] == "auth_refused"  # elsewhere: retype it
    assert seen.verified[-1][1] is None


async def test_an_edit_for_another_login_drops_the_stored_secret(
    api: Api, seen: Seen
) -> None:
    """ADR 0019 review: only the fields that pick within the same server and login
    (``credentials.KEEPS_SECRETS``) keep it; a changed user must retype it."""
    a = await admin(api)
    await a.save()
    other = await a.save(CONFIG | {"user": "auditor"}, {"password": ""})
    assert other.json()["reason"] == "auth_refused"
    assert seen.verified[-1][1] is None  # never the reader's password
    tls = await a.save(CONFIG | {"tls": "require"}, {"password": ""})
    assert tls.status_code == 200, tls.text
    assert seen.verified[-1][1] == PASSWORD


async def test_an_edit_keeps_a_stored_ca_only_where_it_points(
    api: Api, db: Sessions, seen: Seen
) -> None:
    a = await admin(api)
    ca = {"ca_pem": "-----BEGIN CERTIFICATE-----"}
    first = (await a.save(CONFIG | ca)).json()
    kept = await a.save(CONFIG | {"database": "erp2"}, {"password": ""})
    assert kept.status_code == 200, kept.text
    assert kept.json()["credentials"]["ca_set"] is True  # left out: the stored one
    moved = await a.save(CONFIG | {"port": 6543}, {"password": PASSWORD})
    assert moved.status_code == 200, moved.text
    assert moved.json()["credentials"]["ca_set"] is False  # elsewhere: paste it again
    async with db() as session:
        row = await connections.get_connection(
            session, first["project_id"], first["id"]
        )
    assert row is not None
    assert "ca_pem" not in row.config


async def test_a_file_is_kept_on_edit_and_capped(
    api: Api, db: Sessions, seen: Seen
) -> None:
    a = await admin(api)
    saved = await a.save({"database": "erp"}, file=FILE)
    assert saved.status_code == 200, saved.text
    assert seen.verified[-1][2] == FILE
    file = saved.json()["credentials"]["file"]
    assert (file["name"], file["size"], file["uploaded_by"]) == ("erp.db", 100, "ada")
    again = await a.save({"database": "erp"})
    assert again.status_code == 200
    assert seen.verified[-1][2] == FILE  # no file sent: the stored one
    assert again.json()["credentials"]["file"] == file
    async with db() as session:
        assert await connections.db_file_sha(session, saved.json()["id"]) is not None
    server = await a.save(file=FILE)  # a server's form: its file is never stored
    assert server.status_code == 200, server.text
    assert seen.verified[-1][2] is None
    async with db() as session:
        assert await connections.db_file_sha(session, server.json()["id"]) is None
    big = await a.save({"database": "erp"}, file=b"x" * (20 * 1024 * 1024 + 1))
    assert big.status_code == 413


async def test_only_admins_and_only_credentials_plugins(
    api: Api, seen: Seen, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = await admin(api)
    val = await bearer(a.http, "val")
    assert (await a.save(headers=val)).status_code == 403
    plugin: Plugin = importlib.import_module("iq_toy").plugin
    oauth = plugin.manifest.model_copy(update={"auth": "oauth2"})
    monkeypatch.setattr(plugin, "manifest", oauth)
    assert (await a.save()).status_code == 409
    missing = await a.http.post(
        f"/api/projects/{a.pid}/connections/nope/credentials",
        data={"config": "{}"},
        headers=a.ada,
    )
    assert missing.status_code == 404
