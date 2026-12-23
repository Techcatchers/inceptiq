"""Tickets into CRs at the edges (ADR 0011 §4, §5), with the repositories in memory:
retries, ordering, a failure mid-batch, out-of-order news, the read mark across
statuses and the re-read cap, and what the log lines leave out."""

import uuid

import pytest

from core.cr import external, intake, replies, reread_limits
from core.cr.bundle import LOGIQ
from core.cr.tests.store import Store
from core.cr.tests.ticket_world import (
    CONNECTION,
    NO_SESSION,
    ORG,
    PROJECT,
    REF,
    SOFIA,
    at,
    item,
    make_store,
)
from core.db.cr_rows import NewEvent
from core.integrations.tickets import ExternalRef, TicketItem, Who
from core.logging import captured

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


def other(key: str) -> ExternalRef:
    return REF.model_copy(update={"key": key})


async def test_a_whole_batch_read_again_changes_nothing(store: Store) -> None:
    batch = [
        item("opened"),
        item("comment", dedupe="acme:REQ-7#c1"),
        item("edited", dedupe="acme:REQ-7@aaa"),
        item("edited", dedupe="acme:REQ-7@bbb"),  # a second, different edit
    ]
    first = await external.receive(batch)
    assert [r.outcome for r in first] == ["created", "updated", "updated", "updated"]
    snapshot = (len(store.crs), len(store.events), list(store.queued))
    again = await external.receive(batch)
    assert [r.outcome for r in again] == ["unchanged"] * 4
    assert [r.reason for r in again] == [None] * 4
    assert (len(store.crs), len(store.events), list(store.queued)) == snapshot
    messages = [e for e in store.events if e.type == "message"]
    assert sorted(str(m.data["dedupe"]) for m in messages) == [
        "acme:REQ-7#c1",
        "acme:REQ-7@aaa",
        "acme:REQ-7@bbb",
    ]


async def test_results_come_one_per_item_in_order_with_their_keys(
    store: Store,
) -> None:
    keys = ["REQ-3", "REQ-1", "REQ-2", "REQ-1"]
    batch = [item("opened", ref=other(k), dedupe=f"acme:{k}") for k in keys]
    got = await external.receive(batch)
    assert [r.key for r in got] == keys
    assert [r.outcome for r in got] == ["created", "created", "created", "unchanged"]
    assert got[1].cr_id == got[3].cr_id
    assert len({r.cr_id for r in got}) == 3
    assert await external.receive([]) == []


async def test_a_failure_mid_batch_keeps_what_came_before_and_a_retry_is_safe(
    store: Store,
) -> None:
    bad = item("opened", ref=other("REQ-2"), connection_id=uuid.uuid4())
    batch = [item("opened"), bad, item("opened", ref=other("REQ-3"))]
    with pytest.raises(LookupError):
        await external.receive(batch)
    assert [c.external_key for c in store.crs.values()] == ["REQ-7"]
    assert store.queued == [f"understand:{next(iter(store.crs))}"]
    batch[1] = item("opened", ref=other("REQ-2"))
    got = await external.receive(batch)
    assert [r.outcome for r in got] == ["unchanged", "created", "created"]
    assert sorted(c.external_key or "" for c in store.crs.values()) == [
        "REQ-2",
        "REQ-3",
        "REQ-7",
    ]
    assert len(store.queued) == 3  # one run per CR, none twice


async def test_news_before_its_cr_is_no_cr_and_lands_once_the_cr_exists(
    store: Store,
) -> None:
    early = item("comment", dedupe="acme:REQ-7#c1")
    (first,) = await external.receive([early])
    assert (first.outcome, first.reason) == ("unchanged", "no_cr")
    assert not [e for e in store.events if e.type == "message"]
    await external.receive([item("opened")])
    (late,) = await external.receive([early])
    assert (late.outcome, late.reason) == ("updated", None)


async def test_a_held_issue_is_never_given_to_anyone_and_news_of_it_is_held(
    store: Store,
) -> None:
    nobody = Who(account="acc-nobody", name="Nobody Atall")
    anon = item("opened", reporter=None, ref=other("REQ-8"))
    stranger = item("opened", reporter=nobody)
    comment = item("comment", reporter=nobody, by="acc-sofia")
    with captured() as lines:
        got = await external.receive([anon, stranger, comment])
    assert [(r.outcome, r.reason, r.cr_id) for r in got] == [
        ("held", "unmapped_reporter", None)
    ] * 3
    assert store.crs == {}
    assert store.queued == []
    shown = repr(lines)
    for leaked in ("Nobody Atall", "Sofia", "acc-nobody", "acc-sofia"):
        assert leaked not in shown
    for line in lines:
        assert line["event"] == "ticket.held"


async def test_ingest_lines_carry_no_ticket_text_or_names(store: Store) -> None:
    with captured() as lines:
        await external.receive(
            [item("opened"), item("edited", text="Secret edit text")]
        )
    shown = repr(lines)
    for leaked in ("Secret edit text", "Pay 8%", "Sofia", "Someone", "acc-sofia"):
        assert leaked not in shown
    assert [line["event"] for line in lines].count("ticket.ingested") == 2


@pytest.mark.parametrize(
    ("status", "read", "requeued"),
    [
        ("received", True, False),
        ("understanding", True, False),
        ("reopened", True, False),
        ("needs_clarification", True, True),
        ("awaiting_answers", True, True),
        ("exploring", False, False),
        ("in_business_review", False, False),
        ("approved", False, False),
        ("on_hold", False, False),
    ],
)
async def test_an_owner_edit_is_read_only_where_logiq_reads(
    store: Store, status: str, read: bool, requeued: bool
) -> None:
    (opened,) = await external.receive([item("opened")])
    cr_id = str(opened.cr_id)
    at(store, cr_id, status)
    before = len(store.queued)
    (got,) = await external.receive([item("edited")])
    assert got.outcome == "updated"
    assert got.reason == (None if read else "stored_not_read")
    assert (len(store.queued) - before == 1) is requeued
    (message,) = [e for e in store.events if e.type == "message"]
    assert message.data["read"] is read


async def test_the_reread_cap_stores_a_reply_as_not_read(store: Store) -> None:
    (opened,) = await external.receive([item("opened")])
    cr_id = str(opened.cr_id)
    for _ in range(reread_limits.MAX_REREADS):
        await store.add_event(
            NO_SESSION,
            ORG,
            cr_id,
            NewEvent(
                type="status_changed",
                actor=LOGIQ,
                to_status="reopened",
                reason=reread_limits.REASON,
            ),
        )
    at(store, cr_id, "awaiting_answers")
    (got,) = await external.receive([item("comment")])
    assert (got.outcome, got.reason) == ("updated", "stored_not_read")
    assert store.crs[cr_id].status == "awaiting_answers"  # not reopened past the cap


async def test_identical_replies_typed_here_both_post(store: Store) -> None:
    cr, _ = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, "x", None)
    one = await replies.post(NO_SESSION, store.crs[cr.id], SOFIA.id, "same")
    two = await replies.post(NO_SESSION, store.crs[cr.id], SOFIA.id, "same")
    assert (one.new, two.new) == (True, True)
    assert "dedupe" not in one.event.data
    assert "source_system" not in one.event.data


async def test_a_ticket_connection_that_is_gone_raises_not_skips(store: Store) -> None:
    ghost = item("opened", connection_id=uuid.uuid4())
    assert ghost.connection_id != CONNECTION
    with pytest.raises(LookupError):
        await external.receive([ghost])


def test_ticket_item_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError, match="extra"):
        TicketItem.model_validate({**item("opened").model_dump(), "extra": 1})


async def test_a_retried_unread_reply_still_says_so(store: Store) -> None:
    """A dedupe hit on a reply stored but not re-read reports ``stored_not_read``
    again, so a retried batch doesn't lose the mark."""
    (opened,) = await external.receive([item("opened")])
    at(store, str(opened.cr_id), "exploring")
    first, again = await external.receive([item("edited"), item("edited")])
    assert (first.outcome, first.reason) == ("updated", "stored_not_read")
    assert (again.outcome, again.reason) == ("unchanged", "stored_not_read")


async def test_a_held_line_names_the_issue_key(store: Store) -> None:
    del store
    with captured() as lines:
        await external.receive([item("opened", reporter=None)])
    (line,) = lines
    assert line["attrs"] == {"reason": "unmapped_reporter", "key": "REQ-7"}
