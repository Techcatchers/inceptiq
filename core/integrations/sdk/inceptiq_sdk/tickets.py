"""Tickets as nodes (ADR 0011 §2): no new record classes, typed attrs.

A tickets plugin returns one project's issues from ``export_transactions`` as ``Node``s
of kind ``issue`` (ref: the issue's key), plus its ``component`` nodes on a full read.
It builds each node's attrs from the model for its kind (``model_dump(mode="json")``);
core validates them on read with ``check``, and so does the testkit. No edges: links
and components stay in attrs.

**Never in attrs:** emails, avatars, time zones, watchers, worklogs, attachments,
the change history, custom fields or the raw document. An issue with a security level
and a comment with a visibility restriction aren't returned at all.
"""

import hashlib
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints, ValidationError

from inceptiq_sdk.errors import PluginContractError, describe
from inceptiq_sdk.inputs import Query
from inceptiq_sdk.records import Node, Record, Str1

MAX_TEXT = 10_000
"""An issue's text, as a CR's own limit."""
MAX_COMMENT = 4_000
MAX_COMMENTS = 50
"""The newest comments kept per issue."""
LAST_TEXT_EDITOR = "last_text_editor"
"""The ``Fact`` predicate ``export_transactions(editors=True)`` returns per issue: its
value is a ``Who`` dump, or ``None`` when no edit of the summary or text is recorded.
Core reads it to name an edit's author and never stores it."""
WITHHELD = "withheld"
"""The ``Fact`` predicate for an issue of the project the read saw but won't return
(a security level, say): value ``None``. Core deletes any row it holds for it, so an
issue restricted after it was stored doesn't linger."""


class TicketKind(StrEnum):
    ISSUE = "issue"
    COMPONENT = "component"


KINDS = frozenset(kind.value for kind in TicketKind)


class Who(Record):
    """A person in the system: their stable account ID and display name, never an
    email."""

    account: Str1
    name: str


class Link(Record):
    key: Str1
    """The linked issue's key; it may be outside the scope."""
    type: Str1
    """The link type's name, such as ``Relates``."""
    direction: Literal["inward", "outward"]


class Comment(Record):
    id: Str1
    author: Who | None
    at: AwareDatetime
    text: Annotated[str, StringConstraints(max_length=MAX_COMMENT)]


class IssueAttrs(Record):
    summary: str
    text: Annotated[str, StringConstraints(max_length=MAX_TEXT)]
    """The description as plain text. Free text: never logged."""
    status: str
    issue_type: str
    components: list[str] = Field(default_factory=list[str])
    reporter: Who | None
    """``None`` for an anonymous issue: nobody can own its CR."""
    links: list[Link] = Field(default_factory=list[Link])
    comments: list[Comment] = Field(
        default_factory=list[Comment], max_length=MAX_COMMENTS
    )
    """The newest ``MAX_COMMENTS``, oldest first."""
    created: AwareDatetime
    updated: AwareDatetime
    url: Str1
    """Where a person opens the issue."""
    text_hash: Str1
    """``text_hash(summary, text)``: core compares it to spot an edit."""


class ComponentAttrs(Record):
    lead: Who | None = None


ATTRS: dict[str, type[Record]] = {
    TicketKind.ISSUE: IssueAttrs,
    TicketKind.COMPONENT: ComponentAttrs,
}


def text_hash(summary: str, text: str) -> str:
    """The hex SHA-256 of an issue's summary and text, the same in every plugin."""
    return hashlib.sha256(f"{summary}\n{text}".encode()).hexdigest()


class TicketQuery(Query):
    """``export_transactions``' input for a tickets plugin: one project's issues.
    ``since`` and ``until`` (from ``Query``) are not read.

    - **Full:** no ``updated_since``, ``filter`` or ``keys``: every issue, newest first
      (a ceiling the plugin names), plus the project's components.
    - **Incremental:** ``updated_since``: the issues updated from then, newest first.
    - **Filtered:** ``filter`` (the system's own query language, opaque to core),
      with ``updated_since``: the matching issues, **oldest first**.
    - **By keys:** ``keys``: those issues if they are the project's, in any order; a
      key the project doesn't hold is left out. ``editors``: plus a
      ``LAST_TEXT_EDITOR`` fact per issue.

    Every read adds a ``WITHHELD`` fact per issue of the project it saw and withheld.
    """

    resource: Str1
    """A ref from ``Connection.resources()``."""
    updated_since: AwareDatetime | None = None
    filter: Annotated[str, StringConstraints(min_length=1, max_length=2000)] | None = (
        None
    )
    keys: list[Str1] = Field(default_factory=list[str], max_length=50)
    editors: bool = False


def check(node: Node) -> Record | None:
    """``node``'s attrs as its kind's model, or ``None`` for a kind without one.

    Raises:
        PluginContractError: The attrs don't fit. The message names fields, never
            values: a summary or a name may hold anything.
    """
    model = ATTRS.get(node.kind)
    if model is None:
        return None
    try:
        return model.model_validate(node.attrs)
    except ValidationError as exc:
        msg = f"{node.kind} {node.ref}: attrs: {describe(exc)}"
        raise PluginContractError(msg) from None
