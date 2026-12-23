"""A ticket project's sync without a database (ADR 0011 §3, §4): the batch check, the
reason codes and their fixed texts, the previous status read leniently, and the
items one issue makes."""

import uuid
from datetime import UTC, datetime

import pytest

from core.db.rows import ConnectionRow, IntegrationScope
from core.integrations import sync_status, ticket_intake, ticket_sync
from core.integrations.tests.tickets import COMPONENT, LENA, SAM, issue
from core.integrations.tokens import ReconnectNeeded
from inceptiq_sdk import (
    Batch,
    InvalidFilter,
    PluginContractError,
    RateLimited,
    UpstreamError,
)
from inceptiq_sdk.tickets import IssueAttrs as Attrs

ROW = ConnectionRow(
    id=uuid.uuid4(),
    org_id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    plugin_id="toy",
    plugin_version="0.1.0",
    external_id="u",
    account="a",
    config={},
    scopes=[],
    manage_url=None,
    health="ok",
    health_detail="",
    checked_at=None,
    resources=None,
    resources_at=None,
    created_by="ada",
    created_at=datetime.now(UTC),
    tenant=None,
    reconnect_requested_by=None,
    reconnect_requested_at=None,
    scope=IntegrationScope(resources=["site-1/REQ"]),
    enabled=True,
    sync={},
)


def test_the_batch_check_takes_ticket_kinds_once_with_valid_attrs() -> None:
    good = [issue("REQ-1"), COMPONENT]
    assert ticket_sync.checked(Batch(nodes=good)) == good
    with pytest.raises(PluginContractError, match="twice"):
        ticket_sync.checked(Batch(nodes=[issue("REQ-1"), issue("REQ-1")]))
    alien = issue("REQ-2").model_copy(update={"kind": "deal"})
    with pytest.raises(PluginContractError, match="ticket kind"):
        ticket_sync.checked(Batch(nodes=[alien]))
    broken = issue("REQ-3").model_copy(update={"attrs": {"summary": "secret"}})
    with pytest.raises(PluginContractError) as exc:
        ticket_sync.checked(Batch(nodes=[broken]))
    assert "secret" not in str(exc.value)


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (ticket_intake.KeyClashError("x"), "key_clash"),
        (InvalidFilter("x"), "invalid_filter"),
        (ticket_intake.IntakeFailedError("x"), "intake_failed"),
        (UpstreamError(None, "x", reason="site_gone"), "site_gone"),
        (UpstreamError(500, "x", reason="anything else"), "upstream"),
        (RateLimited(5, "x"), "rate_limited"),
        (ReconnectNeeded("x"), "needs_reconnect"),
        (KeyError("x"), "upstream"),
    ],
)
def test_reason_codes_and_their_fixed_texts(exc: Exception, code: str) -> None:
    assert ticket_sync.reason(exc) == code
    failed = sync_status.failure("tickets", exc)
    assert (failed["status"], failed["reason"]) == ("failed", code)
    kept = (
        code in sync_status.TRANSIENT
    )  # the cursor stays: the next tick is incremental
    assert ("sha" not in failed and "indexer" not in failed) is kept
    assert kept or failed["sha"] is None
    assert failed["error"] == ticket_sync.REASONS[code]
    stopped = sync_status.stopped("tickets", timed_out=True)
    assert stopped["reason"] == "timed_out"


def test_an_unreadable_previous_status_starts_afresh() -> None:
    assert ticket_sync.held_status({"sha": "not a time"}).sha is None
    assert ticket_sync.held_status(None).held == []
    held = ticket_sync.held_status({"sha": "2026-11-15T09:00:00Z", "other": 1})
    assert held.sha == datetime(2026, 11, 15, 9, tzinfo=UTC)


def test_an_issue_makes_opened_then_edited_and_new_comments_only() -> None:
    before = Attrs.model_validate(issue("REQ-1", comments=(("c1", SAM),)).attrs)
    after = Attrs.model_validate(
        issue("REQ-1", text="Pay 9%.", comments=(("c1", SAM), ("c2", LENA))).attrs
    )
    fresh = ticket_intake.items_for(ROW, "REQ-1", after, None, None)
    assert [i.kind for i in fresh] == ["opened"]  # existing comments are context
    made = ticket_intake.items_for(ROW, "REQ-1", after, before, LENA)
    assert [(i.kind, i.author, i.dedupe) for i in made] == [
        ("opened", SAM, "toy:REQ-1"),
        ("edited", LENA, f"toy:REQ-1@{after.text_hash}"),
        ("comment", LENA, "toy:REQ-1#cc2"),
    ]
    assert {(i.connection_id, i.reporter) for i in made} == {(ROW.id, SAM)}
    same = ticket_intake.items_for(ROW, "REQ-1", before, before, None)
    assert [i.kind for i in same] == ["opened"]


def test_a_failed_hand_over_logs_the_cr_loops_error_kind() -> None:
    failed = ticket_intake.IntakeFailedError("TimeoutError")
    failed.__cause__ = TimeoutError()
    assert sync_status.error_kind(failed) == "TimeoutError"
    assert sync_status.error_kind(KeyError("x")) == "KeyError"
