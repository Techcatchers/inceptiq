"""Reading issues live, against the synthetic Atlassian (ADR 0011 §1, §2): GET only, on
the allow-list; the query's JQL; security-level issues and restricted comments never
returned; no email; the changelog's last text editor; the filter's refusal in
Atlassian's words. Plus the document-to-text conversion and the pasted-key hook."""

from datetime import UTC, datetime, timedelta

import pytest
from iq_jira import adf, plugin
from iq_jira.connection import _jql
from iq_jira.source import LiveSource, RecordedJira, allowed

from inceptiq_sdk import (
    InvalidFilter,
    PluginContractError,
    RecordedSource,
    UpstreamError,
)
from inceptiq_sdk.http import HttpClient
from inceptiq_sdk.testkit import block_network
from inceptiq_sdk.tickets import LAST_TEXT_EDITOR, TicketQuery, check
from plugins.jira.tests.fake import ADMIN, CLOUD, SITE_URL, FakeJira, recorded
from plugins.jira.tests.test_connect import connect

pytestmark = pytest.mark.anyio
REQ = f"{CLOUD}/REQ"
API = f"/ex/jira/{CLOUD}/rest/api/3"
NOW = datetime(2026, 11, 15, 9, tzinfo=UTC)


@pytest.mark.parametrize(
    ("path", "ok"),
    [
        ("/oauth/token/accessible-resources", True),
        (f"{API}/myself", True),
        (f"{API}/project/search", True),
        (f"{API}/project/REQ/components", True),
        (f"{API}/search/jql", True),
        (f"{API}/issue/REQ-1/comment", True),
        (f"{API}/issue/REQ-1/changelog", True),
        (f"{API}/search", False),  # the old search, never
        (f"{API}/issue/REQ-1", False),
        (f"{API}/issue/REQ-1/attachments", False),
        (f"{API}/issue/REQ-1/worklog", False),
        (f"{API}/issue/REQ-1/watchers", False),
        (f"{API}/user/search", False),
        (f"{API}/webhook", False),
        (f"{API}/issue/cr-1/comment", False),
        (f"{API}/issue/REQ-1/comment/", False),
        (f"{API}/issue/REQ-1/../../myself", False),
        (f"{API}/issue/REQ-1%2Fcomment", False),
        ("/ex/jira/not-a-cloud/rest/api/3/myself", False),
        (f"/ex/confluence/{CLOUD}/rest/api/3/myself", False),
    ],
)
def test_only_the_adrs_calls_are_allowed(path: str, ok: bool) -> None:
    assert allowed(path) is ok


async def test_a_path_off_the_list_is_refused_before_anything_is_sent(
    jira: FakeJira,
) -> None:
    async with HttpClient("https://api.atlassian.com") as http:
        with pytest.raises(PluginContractError, match="allow-list"):
            await LiveSource(http).get(None, f"{API}/issue/REQ-1/attachments")
    assert jira.requests == []


def test_the_jql_for_each_kind_of_read() -> None:
    assert _jql("REQ", TicketQuery(resource=REQ), NOW) == (
        'project = "REQ" ORDER BY updated DESC'
    )
    since = NOW - timedelta(seconds=150)
    incremental = TicketQuery(resource=REQ, updated_since=since)
    assert _jql("REQ", incremental, NOW) == (
        'project = "REQ" AND updated >= "-3m" ORDER BY updated DESC'
    )
    filtered = TicketQuery(resource=REQ, filter="labels = intake", updated_since=since)
    assert _jql("REQ", filtered, NOW) == (
        'project = "REQ" AND (labels = intake) AND updated >= "-3m" ORDER BY updated ASC'
    )
    keyed = TicketQuery(resource=REQ, keys=["REQ-1", "REQ-2"])
    assert _jql("REQ", keyed, NOW) == 'project = "REQ" AND key in ("REQ-1", "REQ-2")'


async def test_a_full_read_skips_restricted_issues_and_comments_and_holds_no_email(
    jira: FakeJira,
) -> None:
    connection, _ = await connect(jira)
    batch = await connection.export_transactions(TicketQuery(resource=REQ))
    refs = [n.ref for n in batch.nodes]
    assert refs == [
        "REQ-3",
        "REQ-1",
        "REQ-2",
        "REQ-4",
        "component:REQ/Payouts",
        "component:REQ/Credits",
    ]  # REQ-5 has a security level; DISP-1 is another project's
    for node in batch.nodes:
        check(node)
    gone = [(f.predicate, f.node.ref) for f in batch.facts]
    assert gone == [("withheld", "REQ-5")]  # core deletes any row it holds for it
    cr1 = next(n for n in batch.nodes if n.ref == "REQ-1").attrs
    assert [c["id"] for c in cr1["comments"]] == ["10200", "10201"]  # type: ignore[index,union-attr]
    assert "HR note" not in str(cr1)  # the restricted comment
    assert cr1["url"] == f"{SITE_URL}/browse/REQ-1"
    assert cr1["links"] == [
        {"key": "DISP-1", "type": "Relates", "direction": "outward"}
    ]
    stored = batch.model_dump_json()
    for secret in ("@kestrel.example", "avatar", "Europe/London", "Visible to HR"):
        assert secret not in stored
    assert len(jira.calls("/issue/REQ-1/comment")) == 1  # 3 comments, 2 in the search
    assert {r.method for r in jira.requests} == {"GET"}
    assert jira.calls("/changelog") == []  # only when asked


async def test_an_incremental_or_filtered_read_has_no_components(
    jira: FakeJira,
) -> None:
    connection, _ = await connect(jira)
    since = datetime.now(UTC) - timedelta(minutes=5)
    for query in (
        TicketQuery(resource=REQ, updated_since=since),
        TicketQuery(resource=REQ, filter="labels = intake", updated_since=since),
    ):
        batch = await connection.export_transactions(query)
        assert {n.kind for n in batch.nodes} == {"issue"}
    assert jira.calls("/components") == []


async def test_by_keys_with_editors_names_the_last_text_editor(jira: FakeJira) -> None:
    connection, _ = await connect(jira)
    query = TicketQuery(resource=REQ, keys=["REQ-1", "DISP-1", "REQ-404"], editors=True)
    batch = await connection.export_transactions(query)
    assert [n.ref for n in batch.nodes] == ["REQ-1"]  # DISP-1 isn't this project's
    (fact,) = batch.facts
    assert (fact.predicate, fact.value) == (
        LAST_TEXT_EDITOR,
        {
            "account": "712020:0a1b2c3d-0000-4000-8000-00000000a001",
            "name": "Sofia Lindqvist",
        },
    )  # the status change after it isn't a text edit
    assert "Pay 8% on bookings" not in batch.model_dump_json()  # the change's text
    unknown = await connection.export_transactions(
        TicketQuery(resource=REQ, keys=["REQ-404"])
    )
    assert unknown.nodes == []  # Atlassian refuses an unknown key: not an error


async def test_a_refused_filter_raises_atlassians_words_and_a_good_one_counts(
    jira: FakeJira,
) -> None:
    connection, _ = await connect(jira)
    assert await connection.matches(REQ, "labels = intake") == 4  # not REQ-5 or DISP-1
    (search,) = jira.calls("/search/jql")[:1]
    assert search.url.params["jql"] == 'project = "REQ" AND (labels = intake)'
    assert search.url.params["fields"] == "project,security"
    jira.refuse_jql = "Field 'labls' does not exist or you do not have permission."
    with pytest.raises(InvalidFilter, match="Field 'labls' does not exist"):
        await connection.matches(REQ, "labls = intake")
    with pytest.raises(InvalidFilter):
        await connection.export_transactions(
            TicketQuery(resource=REQ, filter="labls = x", updated_since=NOW)
        )


async def test_a_ref_on_a_site_that_left_the_grant_is_site_gone(jira: FakeJira) -> None:
    connection, _ = await connect(jira)
    other = "0b7e3f9c-2d4a-4e6b-9c8d-7a6b5c4d3e2f/REQ"
    with pytest.raises(UpstreamError, match="isn't in the grant") as exc:
        await connection.export_transactions(TicketQuery(resource=other))
    assert exc.value.reason == "site_gone"


def test_documents_become_plain_text() -> None:
    document = {
        "type": "doc",
        "content": [
            {
                "type": "heading",
                "attrs": {"level": 2},
                "content": [{"type": "text", "text": "Rule"}],
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Pay "},
                    {"type": "mention", "attrs": {"id": "x", "text": "@Lena"}},
                    {"type": "hardBreak"},
                    {"type": "emoji", "attrs": {"shortName": ":ok:", "text": "👍"}},
                ],
            },
            {
                "type": "orderedList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "one"}],
                            }
                        ],
                    },
                    {
                        "type": "listItem",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "two"}],
                            }
                        ],
                    },
                ],
            },
            {"type": "codeBlock", "content": [{"type": "text", "text": "rate = 0.08"}]},
            {
                "type": "table",
                "content": [
                    {
                        "type": "tableRow",
                        "content": [
                            {
                                "type": "tableCell",
                                "content": [
                                    {
                                        "type": "paragraph",
                                        "content": [{"type": "text", "text": "a"}],
                                    }
                                ],
                            },
                            {
                                "type": "tableCell",
                                "content": [
                                    {
                                        "type": "paragraph",
                                        "content": [{"type": "text", "text": "b"}],
                                    }
                                ],
                            },
                        ],
                    }
                ],
            },
            {
                "type": "mediaSingle",
                "content": [{"type": "media", "attrs": {"id": "m"}}],
            },
            {"type": "rule"},
        ],
    }
    assert adf.to_text(document, 10_000) == (
        "## Rule\n\nPay @Lena\n👍\n\n1. one\n2. two\n\n```\nrate = 0.08\n```\n\na | b\n\n---"
    )
    assert adf.to_text(document, 7) == "## Rule"
    assert adf.to_text(None, 100) == ""
    assert (
        adf.to_text(
            {"type": "unknownThing", "content": [{"type": "text", "text": "kept"}]}, 9
        )
        == "kept"
    )


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("REQ-7", "REQ-7"),
        ("  CR-1042\n", "CR-1042"),
        (f"{SITE_URL}/browse/REQ-7", "REQ-7"),
        (f"{SITE_URL}/browse/REQ-7/", "REQ-7"),
        ("Pay 8% on REQ-7", None),
        ("cr-7", None),
        ("REQ-0", None),
        ("http://kestrel-sandbox.atlassian.net/browse/REQ-7", None),
        ("https://atlassian.net.evil.example/browse/REQ-7", None),
        (f"{SITE_URL}/browse/REQ-7#frag", None),
        (f"{SITE_URL}/jira/software/projects/REQ/boards/1", None),
    ],
)
def test_ticket_key_recognises_a_whole_key_or_issue_url(
    text: str, key: str | None
) -> None:
    assert plugin.ticket_key(text) == key


def test_the_recorded_admin_is_synthetic() -> None:
    assert str(ADMIN["emailAddress"]).endswith(".example")
    assert recorded("_recorded.json") == {"recorded_at": "2026-11-15T09:00:00Z"}


async def test_recorded_mode_answers_every_read_from_the_payloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    block_network(monkeypatch)
    connection = await plugin.connect({"client_id": "c", "mode": "recorded"}, {})
    assert (await connection.health()).detail == "recorded payloads"
    assert [r.ref for r in await connection.resources()] == [REQ, f"{CLOUD}/DISP"]
    full = await connection.export_transactions(TicketQuery(resource=REQ))
    assert len(full.nodes) == 6
    keyed = TicketQuery(resource=REQ, keys=["REQ-1"], editors=True)
    assert len((await connection.export_transactions(keyed)).facts) == 1
    assert await connection.matches(REQ, "labels = x") == 4
    with pytest.raises(PluginContractError):
        await RecordedJira(RecordedSource("iq_jira")).get(None, f"{API}/issue/REQ-1")
