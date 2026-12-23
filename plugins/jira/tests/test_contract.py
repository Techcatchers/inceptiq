from collections.abc import Mapping
from typing import ClassVar

from iq_jira import plugin
from pydantic import JsonValue

from inceptiq_sdk.testkit import PluginContract

CLOUD = "5f1c9e2a-7b3d-4c8e-9a10-2b6d8e4f0a11"


class TestContract(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {
        "client_id": "synthetic-jira-client-4c2e"
    }
    query: ClassVar[Mapping[str, JsonValue]] = {"resource": f"{CLOUD}/REQ"}
