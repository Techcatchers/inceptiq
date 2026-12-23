"""A connection as the API sends it (ADR 0003 §2, ADR 0013 §9): never a token or a
secret; the whole grant, the authorizing account, the tenant and a credentials
connection's details to admins only."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, JsonValue

from core.db.rows import (
    ConnectionRow,
    FileInfo,
    HealthState,
    IntegrationScope,
    SetBy,
)
from core.integrations import service
from inceptiq_sdk import Resource


class ReconnectRequest(BaseModel):
    """Someone asked an admin to reconnect: who, and when."""

    by: str
    at: AwareDatetime


HIDDEN_CONFIG = frozenset({"address", "ca_pem"})
"""Config never sent: the pinned address is core's, and a CA certificate's contents
show only as ``ca_set``."""


class CredentialsOut(BaseModel):
    """A credentials connection's details for admins (ADR 0013 §9). Never a secret,
    the pinned address or a CA certificate's contents."""

    config: dict[str, JsonValue]
    """The connection fields the admin gave, such as the host, port and user."""
    ca_set: bool
    """A CA certificate was given."""
    server_version: str | None
    warnings: list[str]
    """Codes the web words, such as ``create_on_schema``."""
    secrets_set: SetBy | None
    """Who gave the password, and when; never the password."""
    file: FileInfo | None
    health_code: str | None
    """Why the last health check failed, as a code the web words."""
    privileges: list[str]
    """For ``role_can_write``: the write privilege kinds found."""


def _credentials(row: ConnectionRow) -> CredentialsOut | None:
    details = row.details
    if details is None:
        return None
    return CredentialsOut(
        config={k: v for k, v in row.config.items() if k not in HIDDEN_CONFIG},
        ca_set=bool(row.config.get("ca_pem")),
        **details.model_dump(
            include={"server_version", "warnings", "health_code", "privileges"}
        ),
        secrets_set=details.secrets_set,
        file=details.file,
    )


class ConnectionOut(BaseModel):
    """A project's connection, never with a token. ``account``, ``tenant`` and
    ``resources`` are sent to admins only."""

    id: uuid.UUID
    project_id: uuid.UUID
    plugin_id: str
    plugin_version: str
    account: str | None
    """The authorizing user in the system; admins only."""
    scopes: list[str]
    manage_url: str | None
    health: HealthState | None
    """``needs_reconnect``: admins see Reconnect, everyone else "ask an admin"."""
    health_detail: str
    checked_at: AwareDatetime | None
    resources: list[Resource] | None
    """Admins: every resource the grant reaches. Everyone else: the in-scope ones only,
    each with its ref (already in ``scope``), name and only the ``SHOWN`` attrs."""
    resources_at: AwareDatetime | None
    created_by: str
    """The INCEPTIQ login that connected it."""
    created_at: AwareDatetime
    tenant: str | None
    """The account or tenant the user signed in to, when the system has one; admins
    only."""
    reconnect_request: ReconnectRequest | None
    """Set while ``needs_reconnect`` once someone asked; everyone sees it."""
    scope: IntegrationScope
    enabled: bool
    sync: dict[str, JsonValue]
    missing: list[str]
    """Refs in the scope the connection can no longer read: "access removed"."""
    via: Literal["sign_in", "credentials"]
    """How it connected (ADR 0019 §1), for every role: ``credentials`` when an admin's
    form stored it (its row has details), ``sign_in`` for an OAuth grant. Never a
    secret."""
    credentials: CredentialsOut | None = None
    """A credentials connection's details (ADR 0013 §9); admins only."""


SHOWN = frozenset({"site_url", "site_name", "project_name", "schema", "view"})
"""A resource's attrs a non-admin sees: where it lives and what it is called."""


def _visible(row: ConnectionRow) -> list[Resource] | None:
    """The in-scope resources, names only: what a non-admin may see of the grant."""
    if row.resources is None:
        return None
    scoped = set(service.in_scope(row))
    return [
        Resource(
            ref=r.ref,
            name=r.name,
            attrs={k: v for k, v in r.attrs.items() if k in SHOWN},
        )
        for r in row.resources
        if r.ref in scoped
    ]


def connection_out(row: ConnectionRow, *, admin: bool) -> ConnectionOut:
    fields = row.model_dump(
        exclude={
            "org_id",
            "config",
            "external_id",
            "account",
            "tenant",
            "resources",
            "reconnect_requested_by",
            "reconnect_requested_at",
            "details",
        }
    )
    by, at = row.reconnect_requested_by, row.reconnect_requested_at
    return ConnectionOut(
        **fields,
        account=row.account if admin else None,
        tenant=row.tenant if admin else None,
        resources=row.resources if admin else _visible(row),
        reconnect_request=ReconnectRequest(by=by, at=at) if by and at else None,
        missing=service.missing(row.scope, row.resources),
        via="credentials" if row.details is not None else "sign_in",
        credentials=_credentials(row) if admin else None,
    )
