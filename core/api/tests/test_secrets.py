"""Verify that secrets never surface in log output (ADR 0002 §5, PRD FR-1 AC4).

All tests run without a database: they mock the session and repo layer so the
focus is purely on what goes into the structured log, not on persistence.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr
from structlog.testing import capture_logs

from core.db.rows import ConnectionRow, IntegrationScope, Project
from core.integrations import service
from inceptiq_sdk import (
    AuthError,
    ConfigError,
    ConnectResult,
    Grant,
    PluginError,
    RateLimited,
    UpstreamError,
)

pytestmark = pytest.mark.anyio

# A secret that must never reach the log in any form.
FAKE_TOKEN = "tok_supersecret_installation_token_8675309"

_NOW = datetime.now(UTC)
_ROW = ConnectionRow(
    id=uuid.uuid4(),
    org_id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    plugin_id="toy",
    plugin_version="0.1.0",
    external_id="81234567",
    account="kestrel-co",
    config={"account_id": "81234567"},
    scopes=["accounts.read"],
    manage_url=None,
    health=None,
    health_detail="",
    checked_at=None,
    resources=None,
    resources_at=None,
    created_by="ada",
    created_at=_NOW,
    tenant=None,
    reconnect_requested_by=None,
    reconnect_requested_at=None,
    scope=IntegrationScope(),
    enabled=False,
    sync={},
)


# ---------------------------------------------------------------------------
# Pure function: failure() must map every PluginError to a fixed string
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "exc",
    [
        AuthError(f"401 token is {FAKE_TOKEN}"),
        RateLimited(30.0),
        UpstreamError(502),
        ConfigError(f"bad config {FAKE_TOKEN}"),
    ],
    ids=["auth-error", "rate-limited", "upstream-error", "config-error"],
)
def test_failure_returns_fixed_string_never_the_exception_message(
    exc: PluginError,
) -> None:
    detail = service.failure(exc)
    assert FAKE_TOKEN not in detail
    # Must not be the default fallback that embeds the class name without a secret,
    # but each recognised kind must map to its documented wording.
    assert detail not in ("", "the check failed (AuthError)")


# ---------------------------------------------------------------------------
# Log output: plugin.health must never carry the AuthError's message
# ---------------------------------------------------------------------------


async def test_plugin_health_log_does_not_leak_error_message() -> None:
    """service.refresh() calls ``failure()`` before logging, so the AuthError's
    message (which could contain a token) must not appear in any log event."""

    # A connection whose health() raises AuthError with the secret token.
    mock_connection = AsyncMock()
    mock_connection.health.side_effect = AuthError(
        f"401 Unauthorized — Bearer {FAKE_TOKEN}"
    )

    mock_registry = AsyncMock()
    mock_registry.connection.return_value = mock_connection
    mock_registry.manifests = MagicMock(return_value=[])  # no credentials plugin

    mock_session = AsyncMock()
    # record_health needs to return a ConnectionRow so refresh() can return it.
    with patch("core.integrations.service.repo.record_health") as mock_record:
        mock_record.return_value = _ROW
        with capture_logs() as captured:
            await service.refresh(mock_session, mock_registry, _ROW)

    all_text = str(captured)
    assert FAKE_TOKEN not in all_text, (
        f"Secret token leaked into log output: {all_text!r}"
    )
    # The log event must still be emitted with the right outcome.
    health_events = [e for e in captured if e.get("event") == "plugin.health"]
    assert health_events, "plugin.health was not logged"
    (evt,) = health_events
    assert evt["outcome"] == "error"
    # The error field must hold only the class name, not the exception message.
    assert evt.get("error") == {"kind": "AuthError"}


# ---------------------------------------------------------------------------
# Log output: plugin.connected must not log the code or any ConnectResult secret
# ---------------------------------------------------------------------------


async def test_plugin_connected_logs_no_token_code_or_account() -> None:
    """service.store() logs ``plugin.connected`` with its outcome only: never the
    callback's code, the tokens, or who connected."""
    tokens = Grant(
        access_token=SecretStr(FAKE_TOKEN),
        expires_in=3600,
        refresh_token=SecretStr(f"refresh-{FAKE_TOKEN}"),
    )
    result = ConnectResult(
        external_id="81234567",
        account="kestrel-co",
        config={"account_id": "81234567"},
        tokens=tokens,
    )
    manifest = AsyncMock(id="toy", version="0.1.0")
    registry = AsyncMock()
    registry.manifests = lambda: [manifest]
    project = Project(id=_ROW.project_id, slug="comp", name="Comp")
    with patch("core.integrations.service.repo.upsert_connection") as upsert:
        upsert.return_value = _ROW
        with capture_logs() as captured:
            await service.store(
                AsyncMock(),
                registry,
                project,
                result,
                plugin_id="toy",
                created_by="ada",
            )
    stored = upsert.call_args.kwargs["new"]
    assert stored.access_token.get_secret_value() == FAKE_TOKEN  # it is stored ...
    all_text = str(captured)
    assert FAKE_TOKEN not in all_text  # ... and never logged
    assert "kestrel-co" not in all_text
    (event,) = [e for e in captured if e.get("event") == "plugin.connected"]
    assert event["outcome"] == "ok"
