"""``-m live`` only: one search and one components read on the team's Jira Free site
must have the recorded payloads' keys (ADR 0011 task 0, §10). Skipped without live
credentials:

- ``IQ_JIRA_LIVE_TOKEN``: an access token from our 3LO app (an hour);
- ``IQ_JIRA_LIVE_CLOUDID``: the site's cloud ID, from ``accessible-resources``.

The site holds the tickets ``synthetic/jira_tickets.py`` lists, created by hand. GET
only, on the allow-list. The test prints nothing it read: a failure names keys only.
"""

import os

import pytest
from iq_jira.jira import API_HEADERS, API_URL
from iq_jira.source import LiveSource, api, get_json, search
from pydantic import SecretStr

from inceptiq_sdk import fixed_token
from inceptiq_sdk.http import HttpClient
from plugins.jira.tests.fake import recorded

pytestmark = [pytest.mark.live, pytest.mark.anyio]
TOKEN = os.environ.get("IQ_JIRA_LIVE_TOKEN")
CLOUD = os.environ.get("IQ_JIRA_LIVE_CLOUDID")


def keys(items: object) -> set[str]:
    """Every key the items carry, and their ``fields``' keys as ``fields.<key>``."""
    found: set[str] = set()
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            found |= set(item)
            fields = item.get("fields")
            found |= (
                {f"fields.{k}" for k in fields} if isinstance(fields, dict) else set()
            )
    return found


def recorded_issues() -> list[object]:
    pages = (recorded("search-1.json"), recorded("search-2.json"))
    return [i for page in pages if isinstance(page, dict) for i in page["issues"]]


@pytest.mark.skipif(not (TOKEN and CLOUD), reason="no live Jira credentials")
async def test_the_site_answers_with_the_recorded_shape() -> None:
    assert TOKEN is not None
    assert CLOUD is not None
    token = fixed_token(SecretStr(TOKEN))
    async with HttpClient(API_URL, headers=API_HEADERS) as http:
        live = LiveSource(http)
        issues = await search(
            live, token, CLOUD, 'project = "REQ" ORDER BY updated DESC'
        )
        components = await get_json(live, token, api(CLOUD, "project/REQ/components"))
    assert issues, "the site's REQ project holds no issues"
    optional = {"fields.security"}  # Jira Free has no security levels
    missing = keys(recorded_issues()) - keys(issues) - optional - {"expand", "self"}
    assert missing == set(), "recorded issue keys the site doesn't send"
    assert isinstance(components, list)
    assert components, "the site's REQ project has no components"
    assert {"id", "name"} <= keys(components)
