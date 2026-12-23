from collections.abc import Mapping
from typing import ClassVar

from iq_azure_devops import plugin
from pydantic import JsonValue

from inceptiq_sdk.testkit import PluginContract


class TestContract(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {
        "client_id": "00000000-0000-4000-8000-0000000000a1",
        "organization": "kestrel-co",
    }
    scope: ClassVar[Mapping[str, JsonValue]] = {
        "resources": ["kestrel-co/Comp Planning/Comp Planning"]
    }
