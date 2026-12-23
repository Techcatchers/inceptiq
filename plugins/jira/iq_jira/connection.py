"""A connection as one Atlassian user (ADR 0011 §1, §2): the sites they granted, the
projects there, and the issues of one project per read."""

import math
from collections.abc import Callable
from datetime import datetime

from inceptiq_sdk import (
    Batch,
    Connection,
    Health,
    InvalidFilter,
    Mode,
    Node,
    Resource,
    UpstreamError,
)
from inceptiq_sdk.records import parse
from inceptiq_sdk.tickets import TicketQuery
from iq_jira import mapping, source
from iq_jira.mapping import KEY, CommentPage, Site
from iq_jira.source import Source

NO_SITE = "INCEPTIQ isn't granted on any Jira site"
SITE_GONE = "site_gone"
"""The ref's site is no longer in the grant: ``service.missing`` reports its projects."""


def _jql(project: str, query: TicketQuery, now: datetime) -> str:
    """The query's JQL. Keys and project keys were checked against strict patterns,
    so quoting them is safe; the filter is the admin's own, in brackets. A time is a
    relative minute count: JQL reads an absolute one in the user's own time zone."""
    clauses = [f'project = "{project}"']
    if query.keys:
        keys = ", ".join(f'"{k}"' for k in query.keys)
        return f"{clauses[0]} AND key in ({keys})"
    if query.filter is not None:
        clauses.append(f"({query.filter})")
    if query.updated_since is not None:
        minutes = math.ceil((now - query.updated_since).total_seconds() / 60)
        clauses.append(f'updated >= "-{max(minutes, 1)}m"')
    order = "ASC" if query.filter is not None else "DESC"
    return " AND ".join(clauses) + f" ORDER BY updated {order}"


class JiraConnection(Connection):
    def __init__(
        self, mode: Mode, source: Source, observed_at: Callable[[], datetime]
    ) -> None:
        self.mode = mode
        self._source = source
        self._observed_at = observed_at
        self._sites: dict[str, Site] | None = None
        """Note: the grant's sites, read once per connection and again on
        ``health``; a site removed meanwhile answers 401 or 404 until then."""

    async def _read_sites(self) -> dict[str, Site]:
        body = await source.get_json(self._source, self.tokens, source.SITES_PATH)
        self._sites = {site.id: site for site in mapping.sites(body)}
        return self._sites

    async def _site(self, cloud: str) -> Site:
        found = (self._sites or await self._read_sites()).get(cloud)
        if found is None:
            msg = "the project's site isn't in the grant"
            raise UpstreamError(None, msg, reason=SITE_GONE)
        return found

    async def health(self) -> Health:
        """Whether a granted site is still listed and ``myself`` answers there."""
        found = list((await self._read_sites()).values())
        if not found:
            return Health(ok=False, mode=self.mode, detail=NO_SITE)
        path = source.api(found[0].id, "myself")
        mapping.user(await source.get_json(self._source, self.tokens, path))
        detail = "recorded payloads" if self.mode is Mode.RECORDED else "authorized"
        return Health(ok=True, mode=self.mode, detail=detail)

    async def resources(self) -> list[Resource]:
        """Every project on every granted site, keyed ``<cloudid>/<PROJECT_KEY>``."""
        listed: list[Resource] = []
        for site in (await self._read_sites()).values():
            raw = await source.projects(self._source, self.tokens, site.id)
            listed += mapping.resources(site, raw)
        return listed

    async def _issue(self, cloud: str, issue: mapping.Issue, site: Site) -> Node:
        page = issue.fields.comment
        raw = page.comments if page else []
        if page is not None and page.total > len(raw):
            body = await source.comments(self._source, self.tokens, cloud, issue.key)
            raw = parse(CommentPage.model_validate, body, "comments").comments
        return mapping.issue_node(issue, raw, site.url, self._observed_at())

    async def export_transactions(self, query: TicketQuery) -> Batch:
        """Read one Jira project's issues (summary, text, status, components, links,
        the newest comments), never a security-level issue or a restricted comment;
        on a full read, its components too."""
        cloud, project = mapping.split_ref(query.resource)
        site = await self._site(cloud)
        keys = [
            k for k in query.keys if (m := KEY.fullmatch(k)) and m["project"] == project
        ]
        if query.keys and not keys:
            return Batch()
        query = query.model_copy(update={"keys": keys})
        now = self._observed_at()
        try:
            raw = await source.search(
                self._source, self.tokens, cloud, _jql(project, query, now)
            )
        except InvalidFilter:
            if not keys:
                raise
            raw = []  # a key the site doesn't hold is a refused query, not an error
        issues = [
            i for i in mapping.readable(raw, project) if not keys or i.key in keys
        ]
        nodes = [await self._issue(cloud, issue, site) for issue in issues]
        facts = [
            f
            for f in mapping.withheld(raw, project, now)
            if not keys or f.node.ref in keys
        ]
        if keys and query.editors:
            for issue in issues:
                changes = await source.changelog(
                    self._source, self.tokens, cloud, issue.key
                )
                facts.append(mapping.last_text_editor(issue.key, changes, now))
        if not (keys or query.filter or query.updated_since):
            path = source.api(cloud, f"project/{project}/components")
            body = await source.get_json(self._source, self.tokens, path)
            nodes += mapping.components(project, body, now)
        return Batch(nodes=nodes, facts=facts)

    async def matches(self, resource: str, filter: str) -> int:
        """How many of the project's issues ``filter`` matches now, at most 5,000.

        Raises:
            InvalidFilter: Atlassian refused the filter, in its own words.
        """
        cloud, project = mapping.split_ref(resource)
        await self._site(cloud)
        jql = f'project = "{project}" AND ({filter})'
        raw = await source.search(
            self._source, self.tokens, cloud, jql, fields="project,security", page=1000
        )
        return mapping.countable(raw, project)

    async def aclose(self) -> None:
        await self._source.aclose()
