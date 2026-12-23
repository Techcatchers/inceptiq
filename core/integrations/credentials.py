"""Connecting by credentials (ADR 0013 §2), beside OAuth: an admin's form, checked in
order, and stored only once the plugin has verified it. **Saving is the test:**
nothing is stored on a failure.

1. The plugin takes credentials: its auth is ``db_credentials``, or a credentials
   route beside OAuth (``fallback_auth``, ADR 0019 §1).
2. The fields are only its ``connection_fields`` and ``connection_secrets``;
   ``address`` is never accepted from a client.
3. The guard pins the host (``service.pin``).
4. ``verify_credentials``.
5. Store and commit; the caller then checks health and reads the resources, as after
   an OAuth callback.

**Edit** is the same call: a blank secret keeps the stored one, and no file keeps the
stored file. Each refusal is a ``CredentialsRefused`` with a fixed reason, and none
quotes the server. Never logged: a host, a user, a password or a file's name.
"""

import asyncio
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from pydantic import JsonValue, SecretStr

from core.db import Session
from core.db.repos import connections as repo
from core.db.rows import (
    ConnectionDetails,
    ConnectionRow,
    FileInfo,
    NewConnection,
    NewDbFile,
    Project,
    SetBy,
)
from core.integrations import service
from core.integrations.connect_flow import Stored
from core.integrations.netguard import AddressRefused
from core.integrations.registry import Registry
from core.logging import get_logger
from inceptiq_sdk import (
    AuthError,
    ConfigError,
    ConnectRefused,
    ConnectResult,
    UploadSource,
    UpstreamError,
)

MAX_FILE_BYTES = 20 * 1024 * 1024
"""An uploaded file's cap. Note: a bigger database belongs on a server engine."""
VERIFY_TIMEOUT_S = 30.0
"""The whole check: the plugin's own connect and statement limits are shorter."""
PINNED = "address"
WHERE = ("host", "port")
"""Where a connection points: changing either drops the stored secrets."""
CA = "ca_pem"
"""A config value the API never shows (``HIDDEN_CONFIG``), so an edit can't resend it."""
KEEPS_SECRETS = frozenset({PINNED, CA, "database", "tls"})
"""Connection fields an edit may change and keep the stored secrets: they pick within
the same server and login. Any other changed field (a host, a port, a user, an
organization) drops them (ADR 0019 review)."""

log = get_logger("core.integrations.credentials")


class NotCredentials(Exception):  # noqa: N818 - says what it is
    """The plugin connects another way (OAuth): the API answers 409."""


class CredentialsRefused(Exception):  # noqa: N818 - ADR 0013 §2 names it
    """The form was refused, nothing stored. ``reason`` is fixed: ``invalid_field``,
    ``address_refused`` (with ``code``; ``tls_off`` for TLS off outside the allow-list),
    ``auth_refused``, ``role_can_write`` (with ``privileges``), ``tls_failed``,
    ``unreachable`` or ``bad_file`` (with the plugin's ``code``). Codes, never the
    server's words: the web words each one."""

    def __init__(
        self,
        reason: str,
        *,
        code: str | None = None,
        privileges: tuple[str, ...] = (),
        fields: tuple[str, ...] = (),
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.code = code
        self.privileges = privileges
        self.fields = fields


@dataclass(frozen=True)
class Upload:
    name: str
    content: bytes


@dataclass(frozen=True)
class Form:
    """What an admin submitted: the plugin's connection fields, its secrets, and a
    file. Never logged."""

    config: Mapping[str, JsonValue]
    secrets: Mapping[str, SecretStr]
    file: Upload | None = None


def _check_fields(registry: Registry, plugin_id: str, form: Form) -> None:
    plugin = {m.id: m for m in registry.manifests()}.get(plugin_id)
    if plugin is None or plugin_id not in registry.modes():
        msg = f"plugin {plugin_id!r} isn't enabled"
        raise LookupError(msg)
    if not plugin.takes_credentials:
        msg = f"{plugin_id} connects by {plugin.auth}"
        raise NotCredentials(msg)
    fields, secrets = registry.connection_keys(plugin_id)
    unknown = (form.config.keys() - (fields - {PINNED})) | (
        form.secrets.keys() - secrets
    )
    if unknown:
        raise CredentialsRefused("invalid_field", fields=tuple(sorted(unknown)))


def _uploaded(content: bytes) -> UploadSource:
    async def read() -> bytes:
        return content

    return read


async def _stored(
    session: Session, existing: ConnectionRow | None, form: Form
) -> tuple[Stored, NewDbFile | None]:
    """The secrets and file to check: the form's, over the stored ones on an edit. A
    file only for a connection without a host (an uploaded database).
    A stored secret is kept only while every connection field outside
    ``KEEPS_SECRETS`` is the same: an edit that points the connection elsewhere, or
    at another login, must give it again, so a stored secret is never sent where its
    owner didn't type it for."""
    given = {k: v for k, v in form.secrets.items() if v.get_secret_value()}
    if existing is None:
        secrets, sha = given, None
    else:
        keys = (form.config.keys() | existing.config.keys()) - KEEPS_SECRETS
        same = all(form.config.get(k) == existing.config.get(k) for k in keys)
        kept = await repo.read_secrets(session, existing.id) if same else {}
        secrets = kept | given
        sha = await repo.db_file_sha(session, existing.id)
    if form.config.get("host"):  # a server: a file is neither used nor stored
        return Stored(secrets), None
    if form.file is not None:
        content = form.file.content
        new = NewDbFile(
            name=form.file.name,
            size=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            content=content,
        )
        return Stored(secrets, new.sha256, _uploaded(content)), new
    if existing is not None and sha is not None:
        content = await repo.read_db_file(session, existing.id) or b""
        return Stored(secrets, sha, _uploaded(content)), None
    return Stored(secrets), None


def _with_kept_ca(
    existing: ConnectionRow | None, form: Form
) -> Mapping[str, JsonValue]:
    """The form's config, keeping a stored CA certificate an edit leaves out: only while
    the host, port and TLS mode are the same, like the secrets in ``_stored``."""
    config = form.config
    if (
        existing is None
        or config.get(CA)
        or not existing.config.get(CA)
        or any(config.get(k) != existing.config.get(k) for k in (*WHERE, "tls"))
    ):
        return config
    return {**config, CA: existing.config[CA]}


def _refusal(exc: Exception) -> CredentialsRefused:
    """A plugin's refusal by kind: its message may quote the server."""
    if isinstance(exc, ConnectRefused):
        return CredentialsRefused(exc.reason, code=exc.code, privileges=exc.privileges)
    if isinstance(exc, ConfigError):
        return CredentialsRefused("invalid_field", fields=exc.fields)
    reason, privileges = service.refusal(exc)
    return CredentialsRefused(reason, privileges=privileges)


async def _verify(
    registry: Registry, plugin_id: str, config: Mapping[str, JsonValue], stored: Stored
) -> ConnectResult:
    try:
        pinned = await service.pin(registry, plugin_id, config)
    except AddressRefused as exc:
        raise CredentialsRefused("address_refused", code=exc.code.value) from None
    except ConfigError as exc:
        raise CredentialsRefused("invalid_field", fields=exc.fields) from None
    try:
        async with asyncio.timeout(VERIFY_TIMEOUT_S):
            return await registry.verify_credentials(
                plugin_id, config=pinned, stored=stored
            )
    except (ConnectRefused, AuthError, ConfigError, UpstreamError, TimeoutError) as exc:
        refused = _refusal(exc)
    log.warning(
        "plugin.connected",
        plugin_id=plugin_id,
        outcome="denied",
        error={"kind": refused.reason},
    )
    raise refused


async def _store(  # noqa: PLR0913 - the flow's parts, by name
    session: Session,
    registry: Registry,
    project: Project,
    plugin_id: str,
    new: NewConnection,
    file: NewDbFile | None,
    *,
    by: str,
) -> ConnectionRow:
    row = await repo.upsert_connection(
        session, project_id=project.id, plugin_id=plugin_id, new=new, created_by=by
    )
    if file is not None:
        await repo.put_db_file(session, row.id, file, by=by)
    elif new.config.get("host"):  # now a server: a file it had goes
        await repo.drop_db_file(session, row.id)
    await session.commit()
    await registry.drop(plugin_id, str(row.id))
    log.info("plugin.connected", plugin_id=plugin_id, outcome="ok")
    return row


def _details(
    existing: ConnectionRow | None,
    form: Form,
    file: NewDbFile | None,
    result: ConnectResult,
    by: str,
) -> ConnectionDetails:
    """The facts an admin sees: a secret given now is set by ``by`` now, a kept one
    keeps who set it; a new file likewise."""
    before = existing.details if existing and existing.details else ConnectionDetails()
    now = datetime.now(UTC)
    given = any(v.get_secret_value() for v in form.secrets.values())
    kept = before.secrets_set if existing and before.secrets_set else None
    if file is not None:
        info = FileInfo(name=file.name, size=file.size, uploaded_by=by, uploaded_at=now)
    else:
        info = None if form.config.get("host") else before.file
    return ConnectionDetails(
        server_version=result.server_version,
        warnings=list(result.warnings),
        secrets_set=SetBy(by=by, at=now) if given else kept,
        file=info,
    )


async def connect(
    session: Session,
    registry: Registry,
    project: Project,
    plugin_id: str,
    form: Form,
    *,
    by: str,
) -> ConnectionRow:
    """Check the form, verify it with the plugin, and store it, committed. Load
    ``project`` through ``service.require_project`` first.

    Raises:
        LookupError: The plugin isn't enabled.
        NotCredentials: It connects by OAuth.
        CredentialsRefused: Any check failed; nothing was stored.
    """
    _check_fields(registry, plugin_id, form)
    existing = await repo.find_connection(session, project.id, plugin_id)
    form = replace(form, config=_with_kept_ca(existing, form))
    stored, file = await _stored(session, existing, form)
    await session.commit()  # no transaction across the network
    result = await _verify(registry, plugin_id, form.config, stored)
    manifest = {m.id: m for m in registry.manifests()}[plugin_id]
    config = {k: v for k, v in form.config.items() if k != PINNED} | result.config
    new = NewConnection(
        plugin_version=manifest.version,
        external_id=result.external_id,
        account=result.account,
        config={k: v for k, v in config.items() if k != PINNED},
        scopes=result.scopes,
        manage_url=result.manage_url,
        tenant=result.tenant,
        secrets=dict(stored.secrets),
        details=_details(existing, form, file, result, by),
    )
    return await _store(session, registry, project, plugin_id, new, file, by=by)
