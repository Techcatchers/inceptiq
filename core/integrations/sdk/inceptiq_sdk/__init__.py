"""inceptiq-sdk: the only package a plugin imports (PRD 04 §2.1, ADR 0001).

The contract tests live in ``inceptiq_sdk.testkit`` (the ``testkit`` extra), which is
not imported here, so plugins don't depend on pytest at runtime. The HTTP client is
``inceptiq_sdk.http`` (ADR 0002 §5), and the SQL facade ``inceptiq_sdk.sql`` (ADR 0013
§1), so neither loads unless a plugin needs it.
"""

from inceptiq_sdk.connect import (
    TOKEN_TIMEOUT_S,
    Checkout,
    ConnectResult,
    Grant,
    Resource,
    TokenSet,
    TokenSource,
    UploadSource,
    fixed_token,
    granted,
)
from inceptiq_sdk.errors import (
    AuthError,
    ConfigError,
    ConnectRefused,
    DatabaseError,
    FixtureMissing,
    InvalidFilter,
    ModeNotSupported,
    PluginContractError,
    PluginError,
    QueryRefused,
    RateLimited,
    UpstreamError,
    VerbNotSupported,
)
from inceptiq_sdk.inputs import (
    ConnectionConfig,
    Credentials,
    Health,
    Mode,
    ProbeInput,
    Query,
    Scope,
)
from inceptiq_sdk.manifest import (
    Auth,
    Category,
    DataClass,
    Freshness,
    Manifest,
    Scopes,
)
from inceptiq_sdk.plugin import (
    ENTRY_POINT_GROUP,
    VERBS,
    Connection,
    Plugin,
)
from inceptiq_sdk.recorded import RecordedSource
from inceptiq_sdk.records import (
    Batch,
    Edge,
    EdgeKind,
    Fact,
    Node,
    NodeRef,
    ProbeResult,
    Provenance,
    Snapshot,
    Str1,
    Value,
)
from inceptiq_sdk.validate import validate_plugin

__all__ = [
    "ENTRY_POINT_GROUP",
    "TOKEN_TIMEOUT_S",
    "VERBS",
    "Auth",
    "AuthError",
    "Batch",
    "Category",
    "Checkout",
    "ConfigError",
    "ConnectRefused",
    "ConnectResult",
    "Connection",
    "ConnectionConfig",
    "Credentials",
    "DataClass",
    "DatabaseError",
    "Edge",
    "EdgeKind",
    "Fact",
    "FixtureMissing",
    "Freshness",
    "Grant",
    "Health",
    "InvalidFilter",
    "Manifest",
    "Mode",
    "ModeNotSupported",
    "Node",
    "NodeRef",
    "Plugin",
    "PluginContractError",
    "PluginError",
    "ProbeInput",
    "ProbeResult",
    "Provenance",
    "Query",
    "QueryRefused",
    "RateLimited",
    "RecordedSource",
    "Resource",
    "Scope",
    "Scopes",
    "Snapshot",
    "Str1",
    "TokenSet",
    "TokenSource",
    "UploadSource",
    "UpstreamError",
    "Value",
    "VerbNotSupported",
    "fixed_token",
    "granted",
    "validate_plugin",
]
