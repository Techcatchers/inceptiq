"""Raw Jira payloads -> SDK records (ADR 0011 §2). Pure: the same code runs in live and
recorded mode. Payload models ignore the fields we don't read, so an email, an avatar,
a time zone or a changelog's text never gets past them.

**Never mapped:** an issue with a security level, or a comment with a ``visibility``
restriction: both reach fewer people than the project. A payload that doesn't parse
raises ``UpstreamError``, never pydantic's error.
"""

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter

from inceptiq_sdk import (
    ConnectResult,
    Fact,
    Grant,
    Node,
    NodeRef,
    Provenance,
    Resource,
    UpstreamError,
)
from inceptiq_sdk.records import parse
from inceptiq_sdk.tickets import (
    LAST_TEXT_EDITOR,
    MAX_COMMENT,
    MAX_COMMENTS,
    MAX_TEXT,
    WITHHELD,
    Comment,
    ComponentAttrs,
    IssueAttrs,
    Link,
    TicketKind,
    Who,
    text_hash,
)
from iq_jira import adf

SYSTEM = "jira"
GRANT = "read:jira-work"
"""A site is ours to read when the grant holds this scope there. ``read:jira-user``
isn't checked here: a site listing one scope but not the other answers ``myself`` 401,
which reads as a refused authorization (reconnect), not as "no site at all"."""
MANAGE_URL = "https://id.atlassian.com/manage-profile/apps"
HIDDEN = ConfigDict(hide_input_in_errors=True, populate_by_name=True)
CLOUD = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROJECT = re.compile(r"[A-Z][A-Z0-9_]{0,9}")
KEY = re.compile(r"(?P<project>[A-Z][A-Z0-9_]{0,9})-[1-9][0-9]{0,8}")
"""An issue key. Safe as a path part and inside a quoted JQL string."""
TEXT_FIELDS = frozenset({"summary", "description"})


class _Payload(BaseModel):
    model_config = HIDDEN


class Site(_Payload):
    id: str
    url: str
    name: str
    scopes: list[str] = Field(default_factory=list[str])


class User(_Payload):
    account_id: str = Field(alias="accountId")
    display_name: str = Field(default="", alias="displayName")


class Project(_Payload):
    key: str
    name: str


class Named(_Payload):
    name: str


class _Component(_Payload):
    id: str
    name: str
    lead: User | None = None


class _LinkedIssue(_Payload):
    key: str


class _IssueLink(_Payload):
    type: Named
    inward: _LinkedIssue | None = Field(default=None, alias="inwardIssue")
    outward: _LinkedIssue | None = Field(default=None, alias="outwardIssue")


class RawComment(_Payload):
    id: str
    author: User | None = None
    body: JsonValue = None
    created: datetime
    visibility: JsonValue = None


class CommentPage(_Payload):
    comments: list[RawComment] = Field(default_factory=list[RawComment])
    total: int = 0


class _Fields(_Payload):
    summary: str = ""
    description: JsonValue = None
    status: Named
    issuetype: Named
    components: list[Named] = Field(default_factory=list[Named])
    reporter: User | None = None
    issuelinks: list[_IssueLink] = Field(default_factory=list[_IssueLink])
    comment: CommentPage | None = None
    created: datetime
    updated: datetime
    security: JsonValue = None
    project: Project


class Issue(_Payload):
    key: str
    fields: _Fields


class _Where(_Payload):
    project: Project
    security: JsonValue = None


class _Brief(_Payload):
    """An issue as far as whose it is and whether it is restricted."""

    key: str
    fields: _Where


class _Change(_Payload):
    field: str = ""


class _History(_Payload):
    author: User | None = None
    items: list[_Change] = Field(default_factory=list[_Change])


SITES = TypeAdapter(list[Site], config=HIDDEN)
PROJECTS = TypeAdapter(list[Project], config=HIDDEN)
COMPONENTS = TypeAdapter(list[_Component], config=HIDDEN)
ISSUES = TypeAdapter(list[Issue], config=HIDDEN)
HISTORIES = TypeAdapter(list[_History], config=HIDDEN)
BRIEFS = TypeAdapter(list[_Brief], config=HIDDEN)


def split_ref(ref: str) -> tuple[str, str]:
    """``<cloudid>/<PROJECT_KEY>``, each part checked before it goes in a path.

    Raises:
        UpstreamError: Anything else.
    """
    cloud, _, key = ref.partition("/")
    if not (CLOUD.fullmatch(cloud) and PROJECT.fullmatch(key)):
        msg = "a project ref isn't <cloudid>/<PROJECT_KEY>"
        raise UpstreamError(None, msg)
    return cloud, key


def sites(payload: JsonValue) -> list[Site]:
    """The sites the grant reaches that we may read, each ID checked."""
    granted = [
        s for s in parse(SITES.validate_python, payload, "sites") if GRANT in s.scopes
    ]
    if not all(CLOUD.fullmatch(s.id) for s in granted):
        msg = "a site's id isn't a cloud ID"
        raise UpstreamError(None, msg)
    return granted


def user(payload: JsonValue) -> User:
    return parse(User.model_validate, payload, "user")


def who(person: User | None) -> Who | None:
    return Who(account=person.account_id, name=person.display_name) if person else None


def connect_result(
    me: User, found: Sequence[Site], *, tokens: Grant, scope: str | None
) -> ConnectResult:
    """The connection is the authorizing user; ``tenant`` names every site, so an
    admin can check none is a client's."""
    return ConnectResult(
        external_id=me.account_id,
        account=me.display_name or me.account_id,
        scopes=sorted((scope or "").split()),
        manage_url=MANAGE_URL,
        tenant=", ".join(s.url for s in found),
        tokens=tokens,
    )


def resources(site: Site, payloads: Sequence[JsonValue]) -> list[Resource]:
    """One per project on ``site``, keyed ``<cloudid>/<PROJECT_KEY>``."""
    listed: list[Resource] = []
    for project in parse(PROJECTS.validate_python, list(payloads), "projects"):
        if PROJECT.fullmatch(project.key):
            listed.append(
                Resource(
                    ref=f"{site.id}/{project.key}",
                    name=f"{site.name} / {project.name}",
                    attrs={
                        "site_name": site.name,
                        "site_url": site.url,
                        "project_name": project.name,
                    },
                )
            )
    return listed


def _seen(ref: str, version: str, observed_at: datetime) -> Provenance:
    return Provenance(
        source_system=SYSTEM,
        source_ref=f"{SYSTEM}:{ref}",
        source_version=version,
        observed_at=observed_at,
    )


def components(project: str, payload: JsonValue, observed_at: datetime) -> list[Node]:
    return [
        Node(
            kind=TicketKind.COMPONENT,
            ref=f"component:{project}/{c.name}",
            name=c.name,
            attrs=ComponentAttrs(lead=who(c.lead)).model_dump(mode="json"),
            provenance=_seen(f"component:{project}/{c.id}", c.id, observed_at),
        )
        for c in parse(COMPONENTS.validate_python, payload, "components")
    ]


def comments(raw: Sequence[RawComment]) -> list[Comment]:
    """The newest ``MAX_COMMENTS`` open to the whole project, oldest first."""
    open_ = sorted((c for c in raw if c.visibility is None), key=lambda c: c.created)
    return [
        Comment(
            id=c.id,
            author=who(c.author),
            at=c.created,
            text=adf.to_text(c.body, MAX_COMMENT),
        )
        for c in open_[-MAX_COMMENTS:]
    ]


def _links(issue: Issue) -> list[Link]:
    found: list[Link] = []
    for link in issue.fields.issuelinks:
        sides: tuple[tuple[Literal["inward", "outward"], _LinkedIssue | None], ...] = (
            ("inward", link.inward),
            ("outward", link.outward),
        )
        for direction, other in sides:
            if other is not None and KEY.fullmatch(other.key):
                found.append(
                    Link(key=other.key, type=link.type.name, direction=direction)
                )
    return found


def issue_node(
    issue: Issue,
    raw_comments: Sequence[RawComment],
    site_url: str,
    observed_at: datetime,
) -> Node:
    """An issue already known to be readable (no security level)."""
    f = issue.fields
    text = adf.to_text(f.description, MAX_TEXT)
    attrs = IssueAttrs(
        summary=f.summary,
        text=text,
        status=f.status.name,
        issue_type=f.issuetype.name,
        components=[c.name for c in f.components],
        reporter=who(f.reporter),
        links=_links(issue),
        comments=comments(raw_comments),
        created=f.created,
        updated=f.updated,
        url=f"{site_url.rstrip('/')}/browse/{issue.key}",
        text_hash=text_hash(f.summary, text),
    )
    return Node(
        kind=TicketKind.ISSUE,
        ref=issue.key,
        name=issue.key,
        attrs=attrs.model_dump(mode="json"),
        provenance=_seen(issue.key, f.updated.isoformat(), observed_at),
    )


def readable(payloads: Sequence[JsonValue], project: str) -> list[Issue]:
    """The page's issues of ``project`` with no security level; any other project's
    (a filter that reached past ``project = X``) is dropped too."""
    issues = parse(ISSUES.validate_python, list(payloads), "issues")
    return [
        i
        for i in issues
        if i.fields.security is None
        and i.fields.project.key == project
        and (m := KEY.fullmatch(i.key)) is not None
        and m["project"] == project
    ]


def _ours(payloads: Sequence[JsonValue], project: str) -> list[_Brief]:
    """The page's issues of ``project`` only: a filter that reached past
    ``project = X`` brings others."""
    return [
        b
        for b in parse(BRIEFS.validate_python, list(payloads), "issues")
        if b.fields.project.key == project
        and (m := KEY.fullmatch(b.key)) is not None
        and m["project"] == project
    ]


def countable(payloads: Sequence[JsonValue], project: str) -> int:
    """How many of the page's issues are the project's and readable."""
    return sum(b.fields.security is None for b in _ours(payloads, project))


def withheld(
    payloads: Sequence[JsonValue], project: str, observed_at: datetime
) -> list[Fact]:
    """A ``WITHHELD`` fact per issue of the project with a security level: core
    deletes any row it holds for it."""
    return [
        Fact(
            node=NodeRef(system=SYSTEM, ref=b.key),
            predicate=WITHHELD,
            value=None,
            provenance=_seen(b.key, "withheld", observed_at),
        )
        for b in _ours(payloads, project)
        if b.fields.security is not None
    ]


def last_text_editor(
    key: str, payloads: Sequence[JsonValue], observed_at: datetime
) -> Fact:
    """Who last changed ``key``'s summary or description, from its changelog (oldest
    first); the changes' text is never read."""
    editor: Who | None = None
    for history in parse(HISTORIES.validate_python, list(payloads), "changelog"):
        if any(change.field in TEXT_FIELDS for change in history.items):
            editor = who(history.author)
    value = editor.model_dump(mode="json") if editor else None
    return Fact(
        node=NodeRef(system=SYSTEM, ref=key),
        predicate=LAST_TEXT_EDITOR,
        value=value,
        provenance=_seen(key, "changelog", observed_at),
    )
