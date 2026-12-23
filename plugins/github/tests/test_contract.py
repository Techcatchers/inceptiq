from collections.abc import Mapping
from typing import ClassVar

from iq_github import plugin
from pydantic import JsonValue

from inceptiq_sdk.testkit import PluginContract


class TestContract(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {
        "app_slug": "inceptiq-dev",
        "client_id": "Iv23liSyntheticId",
    }
    scope: ClassVar[Mapping[str, JsonValue]] = {"resources": ["kestrel-co/erpnext"]}
