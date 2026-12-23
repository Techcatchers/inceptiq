"""Ticket nodes' typed attrs, the query and the plugin's pure key hook (ADR 0011 §1,
§2). Synthetic names only."""

from datetime import UTC, datetime
from importlib.metadata import EntryPoint

import pytest
from pydantic import JsonValue, ValidationError

from inceptiq_sdk import Node, Plugin, PluginContractError, Provenance
from inceptiq_sdk.tickets import (
    MAX_TEXT,
    ComponentAttrs,
    IssueAttrs,
    TicketQuery,
    Who,
    check,
    text_hash,
)

SEEN = Provenance(
    source_system="tracker",
    source_ref="tracker:REQ-1",
    source_version="2026-11-14T10:00:00Z",
    observed_at=datetime(2026, 11, 15, tzinfo=UTC),
)
AT = datetime(2026, 11, 14, 10, tzinfo=UTC)


def issue(**changes: object) -> IssueAttrs:
    fields: dict[str, object] = {
        "summary": "Pay 8%",
        "text": "Net of credits.",
        "status": "To Do",
        "issue_type": "Task",
        "reporter": Who(account="acc-1", name="Sam Reyes"),
        "created": AT,
        "updated": AT,
        "url": "https://tracker.example/REQ-1",
        "text_hash": text_hash("Pay 8%", "Net of credits."),
    }
    return IssueAttrs.model_validate(fields | changes)


def node(kind: str, attrs: dict[str, JsonValue]) -> Node:
    return Node(kind=kind, ref="REQ-1", name="REQ-1", attrs=attrs, provenance=SEEN)


def test_issue_and_component_attrs_round_trip() -> None:
    attrs = issue(comments=[{"id": "1", "author": None, "at": AT, "text": "ok"}])
    assert check(node("issue", attrs.model_dump(mode="json"))) == attrs
    lead = ComponentAttrs(lead=Who(account="acc-2", name="Lena"))
    assert check(node("component", lead.model_dump(mode="json"))) == lead
    assert check(node("deal", {"anything": 1})) is None


def test_bad_attrs_name_the_field_never_the_value() -> None:
    raw = issue().model_dump(mode="json") | {"text": "SECRET" * 2000}
    with pytest.raises(PluginContractError, match="issue REQ-1: attrs: text") as exc:
        check(node("issue", raw))
    assert "SECRET" not in str(exc.value)
    del raw["reporter"]
    with pytest.raises(PluginContractError, match="reporter"):
        check(node("issue", raw))
    with pytest.raises(ValidationError):
        issue(email="sam@example.com")  # attrs are closed: no email can ride along


def test_text_is_capped_and_the_hash_moves_with_the_text() -> None:
    assert issue(text="x" * MAX_TEXT).text == "x" * MAX_TEXT
    assert text_hash("a", "b") != text_hash("a", "c")
    assert text_hash("a", "b") != text_hash("a\nb", "")


def test_a_query_names_one_resource_and_a_bounded_filter() -> None:
    query = TicketQuery(resource="site/REQ", filter="status = Open", keys=["REQ-1"])
    assert (query.updated_since, query.editors) == (None, False)
    with pytest.raises(ValidationError):
        TicketQuery.model_validate({})
    with pytest.raises(ValidationError):
        TicketQuery(resource="site/REQ", filter="")


def test_ticket_key_is_none_by_default(toy_entry_point: EntryPoint) -> None:
    plugin: Plugin = toy_entry_point.load()
    assert plugin.ticket_key("REQ-1") is None
