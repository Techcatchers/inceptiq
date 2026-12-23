"""A synthetic tickets connection and CR-loop receiver for the ticket sync's tests
(ADR 0011 §3 to §5). Made-up keys, people and text."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from core.integrations.tickets import Received, TicketItem
from inceptiq_sdk import Batch, Fact, Node, NodeRef, Provenance
from inceptiq_sdk.tickets import (
    LAST_TEXT_EDITOR,
    WITHHELD,
    Comment,
    ComponentAttrs,
    IssueAttrs,
    TicketQuery,
    Who,
    text_hash,
)

SYSTEM = "toy"
REF = "site-1/REQ"
SAM = Who(account="acc-sam", name="Sam Reyes")
LENA = Who(account="acc-lena", name="Lena Brandt")
T0 = datetime(2026, 11, 15, 9, tzinfo=UTC)


def issue(
    key: str,
    *,
    summary: str = "Pay 8% on closed deals",
    text: str = "Net of credits.",
    minute: int = 0,
    reporter: Who | None = SAM,
    comments: tuple[tuple[str, Who], ...] = (),
) -> Node:
    updated = T0 + timedelta(minutes=minute)
    attrs = IssueAttrs(
        summary=summary,
        text=text,
        status="To Do",
        issue_type="Task",
        reporter=reporter,
        comments=[
            Comment(id=cid, author=who, at=updated, text=f"comment {cid}")
            for cid, who in comments
        ],
        created=T0,
        updated=updated,
        url=f"https://tracker.example/{key}",
        text_hash=text_hash(summary, text),
    )
    return Node(
        kind="issue",
        ref=key,
        name=key,
        attrs=attrs.model_dump(mode="json"),
        provenance=Provenance(
            source_system=SYSTEM,
            source_ref=f"{SYSTEM}:{key}",
            source_version=updated.isoformat(),
            observed_at=T0,
        ),
    )


COMPONENT = Node(
    kind="component",
    ref="component:REQ/Payouts",
    name="Payouts",
    attrs=ComponentAttrs(lead=LENA).model_dump(mode="json"),
    provenance=Provenance(
        source_system=SYSTEM, source_ref="c", source_version="1", observed_at=T0
    ),
)


@dataclass
class Tracker:
    """The project as the fake system holds it: every issue, which ones changed
    since the last read, which ones match the rule, and who last edited each."""

    issues: dict[str, Node] = field(default_factory=dict[str, Node])
    changed: list[str] = field(default_factory=list[str])
    matching: list[str] = field(default_factory=list[str])
    editors: dict[str, Who] = field(default_factory=dict[str, Who])
    queries: list[TicketQuery] = field(default_factory=list[TicketQuery])
    error: Exception | None = None
    withheld: set[str] = field(default_factory=set[str])
    """Keys every read reports as withheld (a security level set since)."""
    during: Callable[[], Awaitable[None]] | None = None
    """Runs inside each read, so a test can look at the status mid-sync."""

    def put(self, node: Node) -> None:
        self.issues[node.ref] = node
        if node.ref not in self.changed:
            self.changed.append(node.ref)

    async def export_transactions(self, query: TicketQuery) -> Batch:
        self.queries.append(query)
        if self.during is not None:
            await self.during()
        if self.error is not None:
            raise self.error
        if query.keys:
            query = query.model_copy(
                update={"keys": [k for k in query.keys if k in self.issues]}
            )
            facts = [
                Fact(
                    node=NodeRef(system=SYSTEM, ref=k),
                    predicate=LAST_TEXT_EDITOR,
                    value=self.editors[k].model_dump() if k in self.editors else None,
                    provenance=self.issues[k].provenance,
                )
                for k in query.keys
                if query.editors
            ]
            return Batch(nodes=[self.issues[k] for k in query.keys], facts=facts)
        gone = [
            Fact(
                node=NodeRef(system=SYSTEM, ref=k),
                predicate=WITHHELD,
                value=None,
                provenance=COMPONENT.provenance,
            )
            for k in sorted(self.withheld)
        ]
        shown = [k for k in self.issues if k not in self.withheld]
        if query.filter is not None:
            nodes = [self.issues[k] for k in self.matching if k in shown]
        elif query.updated_since is not None:
            nodes = [self.issues[k] for k in self.changed if k in shown]
        else:
            nodes = [*(self.issues[k] for k in shown), COMPONENT]
        return Batch(nodes=nodes, facts=gone)


@dataclass
class Receiver:
    """Stands in for ``core/cr/external.receive``: idempotent by key, holds an
    unmapped reporter, marks a reply past ``awaiting_answers``."""

    items: list[TicketItem] = field(default_factory=list[TicketItem])
    crs: dict[str, str] = field(default_factory=dict[str, str])
    unmapped: set[str] = field(default_factory=set[str])
    late: set[str] = field(default_factory=set[str])
    """Keys whose CR is past ``awaiting_answers``: a reply is stored, not read."""
    fail: bool = False

    def _one(self, item: TicketItem) -> Received:
        key = item.ref.key
        if item.reporter is None or item.reporter.account in self.unmapped:
            return Received(key=key, outcome="held", reason="unmapped_reporter")
        if item.kind == "opened":
            if key in self.crs:
                return Received(key=key, outcome="unchanged", cr_id=self.crs[key])
            self.crs[key] = f"CR-{2000 + len(self.crs)}"
            return Received(key=key, outcome="created", cr_id=self.crs[key])
        if item.author != item.reporter:
            return Received(key=key, outcome="unchanged", reason="not_owner")
        late = "stored_not_read" if key in self.late else None
        return Received(key=key, outcome="updated", reason=late, cr_id=self.crs[key])

    async def __call__(self, items: Sequence[TicketItem]) -> list[Received]:
        if self.fail:
            msg = "the CR loop is down"
            raise RuntimeError(msg)
        self.items += items
        return [self._one(item) for item in items]
