"""``-m live`` only: one read of ``IQ Comp Plan`` on the org's sandbox tenant must have
the recorded payloads' shape (ADR 0006 task 0). Skipped without live credentials:

- ``IQ_ANAPLAN_LIVE_TOKEN``: a workspace administrator's access token (35 minutes);
- ``IQ_ANAPLAN_LIVE_MODEL``: ``<workspace_id>/<model_id>`` of ``IQ Comp Plan``;
- ``IQ_PLUGIN_ANAPLAN_API_URL``: the region's API host (default ``api.anaplan.com``).

GET only, on the allow-list. The test prints nothing it read: a failure names keys only.
"""

import os
from datetime import UTC, datetime

import pytest
from iq_anaplan.anaplan import API_HEADERS
from iq_anaplan.mapping import split_ref
from iq_anaplan.source import LiveSource
from iq_anaplan.structure import batch
from pydantic import SecretStr

from inceptiq_sdk import fixed_token
from inceptiq_sdk.http import HttpClient
from plugins.anaplan.tests.fake import structure

pytestmark = [pytest.mark.live, pytest.mark.anyio]
TOKEN = os.environ.get("IQ_ANAPLAN_LIVE_TOKEN")
MODEL = os.environ.get("IQ_ANAPLAN_LIVE_MODEL")
API_URL = os.environ.get("IQ_PLUGIN_ANAPLAN_API_URL", "https://api.anaplan.com")
RECORDED_COMP = "C0A1000000000000000000000000C0A1"


def keys(section: object) -> set[str]:
    """Every key the section's object, or any of its items, carries."""
    items = section if isinstance(section, list) else [section]
    return {key for item in items if isinstance(item, dict) for key in item}


@pytest.mark.skipif(not (TOKEN and MODEL), reason="no live Anaplan credentials")
async def test_iq_comp_plan_has_the_recorded_shape() -> None:
    assert TOKEN is not None
    assert MODEL is not None
    async with HttpClient(API_URL, headers=API_HEADERS) as api:
        live = await LiveSource(api).structure(
            fixed_token(SecretStr(TOKEN)), split_ref(MODEL)
        )
    expected = structure(RECORDED_COMP)
    assert expected is not None
    assert set(live) == set(expected)
    missing = {
        section: sorted(keys(expected[section]) - keys(live[section]))
        for section in expected
        if live[section] and keys(expected[section]) - keys(live[section])
    }
    assert missing == {}, "recorded keys the tenant doesn't send"
    mapped = batch(live, MODEL, datetime.now(UTC))
    assert mapped.nodes[0].name == "IQ Comp Plan"
    assert {n.kind for n in mapped.nodes} >= {"model", "module", "line_item", "list"}
