"""Tickets into CRs (ADR 0011 §5), with the repositories in memory: ``submit``'s
external dedupe, ``replies.post``'s dedupe and ``read`` mark, and ``external.receive``'s
outcomes. ``acme`` stands in for a ticket system: core never names a vendor."""

import pytest

from core.cr import external, intake, replies, tabs, views
from core.cr.bundle import LOGIQ, as_person, load
from core.cr.loop import move
from core.cr.tests.store import Store
from core.cr.tests.ticket_world import (
    LENA,
    NO_SESSION,
    ORG,
    PROJECT,
    REF,
    SECRET,
    SOFIA,
    at,
    item,
    make_store,
)
from core.db.cr_rows import NewEvent
from core.integrations.tickets import Who
from core.logging import captured

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


async def test_submit_dedupes_by_ticket_never_by_the_client_key(store: Store) -> None:
    cr, new = await intake.submit(
        NO_SESSION, ORG, PROJECT, SOFIA, SECRET, None, external=REF
    )
    again, new_again = await intake.submit(
        NO_SESSION, ORG, PROJECT, LENA, "other", None, external=REF
    )
    assert (new, new_again, again.id, again.owner_id) == (True, False, cr.id, SOFIA.id)
    assert (cr.external_system, cr.external_key, cr.external_url) == (
        "acme",
        "REQ-7",
        REF.url,
    )
    client, made = await intake.submit(
        NO_SESSION, ORG, PROJECT, LENA, "mine", "acme:REQ-7"
    )
    assert made
    assert client.id != cr.id  # a client's key never finds a ticket's CR


async def test_a_reply_posts_once_per_dedupe_and_records_whether_it_is_read(
    store: Store,
) -> None:
    cr, _ = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, SECRET, None)
    at(store, cr.id, "awaiting_answers")
    first = await replies.post(
        NO_SESSION, store.crs[cr.id], SOFIA.id, "Close date", dedupe="d1"
    )
    again = await replies.post(
        NO_SESSION, store.crs[cr.id], SOFIA.id, "Close date", dedupe="d1"
    )
    assert (first.new, first.reopened, first.event.data["read"]) == (True, True, True)
    assert (again.new, again.reopened, again.event.id) == (False, False, first.event.id)
    assert store.crs[cr.id].status == "reopened"
    other = await replies.post(NO_SESSION, store.crs[cr.id], LENA.id, "Hm")
    assert other.reopened is False
    assert "read" not in other.event.data  # LOGIQ never reads anyone else's
    at(store, cr.id, "exploring")
    late = await replies.post(NO_SESSION, store.crs[cr.id], SOFIA.id, "Also")
    assert (late.reopened, late.event.data["read"]) == (False, False)


async def test_receive_opens_once_and_holds_an_unmapped_reporter(store: Store) -> None:
    stranger = item(
        "opened",
        reporter=Who(account="acc-nobody", name="Nobody"),
        ref=REF.model_copy(update={"key": "REQ-8"}),
    )
    with captured() as lines:
        got = await external.receive([item("opened"), item("opened"), stranger])
    assert [(r.outcome, r.reason) for r in got] == [
        ("created", None),
        ("unchanged", None),
        ("held", "unmapped_reporter"),
    ]
    cr = store.crs[str(got[0].cr_id)]
    assert (cr.owner_id, cr.external_key, cr.text) == (SOFIA.id, "REQ-7", SECRET)
    assert store.queued == [f"understand:{cr.id}"]
    assert [line["event"] for line in lines] == [
        "cr.received",
        "ticket.ingested",
        "ticket.ingested",
        "ticket.held",
    ]
    assert SECRET not in repr(lines)


async def test_owner_news_is_a_reply_and_anyone_elses_is_posted_nowhere(
    store: Store,
) -> None:
    (opened,) = await external.receive([item("opened")])
    cr_id = str(opened.cr_id)
    at(store, cr_id, "needs_clarification")
    got = await external.receive(
        [
            item("comment"),
            item("comment"),  # the same comment read again: no second message
            item("comment", by="acc-lena", dedupe="acme:REQ-7#c2"),
            item("comment", by="acc-nobody", dedupe="acme:REQ-7#c3"),
        ]
    )
    assert [(r.outcome, r.reason) for r in got] == [
        ("updated", None),
        ("unchanged", None),
        ("unchanged", "not_owner"),
        ("unchanged", "not_owner"),
    ]
    messages = [e for e in store.events if e.type == "message"]
    assert [(m.data["source_system"], m.data["read"]) for m in messages] == [
        ("acme", True)
    ]
    assert store.queued == [f"understand:{cr_id}"] * 2  # opened, then the re-read
    at(store, cr_id, "exploring")
    (late,) = await external.receive([item("edited")])
    assert (late.outcome, late.reason) == ("updated", "stored_not_read")
    entries = tabs.conversation(await load(NO_SESSION, store.crs[cr_id]), SOFIA.id)
    assert [(e.source_system, e.read) for e in entries if e.type == "message"] == [
        ("acme", True),
        ("acme", False),
    ]


async def test_a_pasted_ticket_keeps_its_owner(store: Store) -> None:
    pasted, _ = await intake.submit(
        NO_SESSION, ORG, PROJECT, LENA, SECRET, None, external=REF
    )
    got = await external.receive([item("opened"), item("edited")])
    assert [(r.outcome, r.reason, r.cr_id) for r in got] == [
        ("unchanged", None, pasted.id),
        ("unchanged", "not_owner", pasted.id),
    ]
    assert store.crs[pasted.id].owner_id == LENA.id
    assert not [e for e in store.events if e.type == "message"]


async def test_news_about_an_issue_with_no_cr_changes_nothing(store: Store) -> None:
    (got,) = await external.receive([item("comment")])
    assert (got.outcome, got.reason, got.cr_id) == ("unchanged", "no_cr", None)
    assert store.crs == {}


async def test_the_cr_and_its_request_carry_the_ticket(store: Store) -> None:
    (opened,) = await external.receive([item("opened")])
    bundle = await load(NO_SESSION, store.crs[str(opened.cr_id)])
    out = views.cr_out(bundle, SOFIA.id).external
    assert out is not None
    assert (out.system, out.key, out.url) == ("acme", "REQ-7", REF.url)
    first = tabs.conversation(bundle, SOFIA.id)[0]
    assert (first.text, first.source_system, first.read) == (SECRET, "acme", True)
    typed, _ = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, "Typed", None)
    typed_bundle = await load(NO_SESSION, typed)
    assert views.cr_out(typed_bundle, SOFIA.id).external is None
    assert tabs.conversation(typed_bundle, SOFIA.id)[0].source_system is None


async def test_every_reply_says_whether_it_is_read_typed_here_or_not(
    store: Store,
) -> None:
    """In-app replies carry ``read`` too, and one stored before it was recorded reads
    as its author and the status then say."""
    cr, _ = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, SECRET, None)

    async def legacy(text: str, actor: str) -> None:
        event = NewEvent(type="message", actor=actor, data={"text": text})
        await store.add_event(NO_SESSION, ORG, cr.id, event)

    await move(NO_SESSION, store.crs[cr.id], "understanding", actor=LOGIQ)
    await move(NO_SESSION, store.crs[cr.id], "needs_clarification", actor=LOGIQ)
    await legacy("old, mine", as_person(SOFIA.id))
    await legacy("old, theirs", as_person(LENA.id))
    await replies.post(NO_SESSION, store.crs[cr.id], LENA.id, "typed, theirs")
    await replies.post(NO_SESSION, store.crs[cr.id], SOFIA.id, "typed, mine")
    later = NewEvent(type="status_changed", actor=LOGIQ, to_status="exploring")
    await store.add_event(NO_SESSION, ORG, cr.id, later)  # as the fold reads it
    await legacy("old, late", as_person(SOFIA.id))
    await store.add_event(
        NO_SESSION,
        ORG,
        cr.id,
        NewEvent(type="message", actor=as_person(LENA.id), data={"answer": {}}),
    )
    bundle = await load(NO_SESSION, store.crs[cr.id])
    got = {
        e.text: e.read
        for e in bundle.events
        if e.type == "message"
        for e in [tabs.entry(bundle, e, SOFIA.id)]
    }
    assert got == {
        "old, mine": True,
        "old, theirs": None,  # LOGIQ never reads anyone else's: no mark
        "typed, theirs": None,
        "typed, mine": True,
        "old, late": False,
        "": None,  # an answer is not a reply
    }
