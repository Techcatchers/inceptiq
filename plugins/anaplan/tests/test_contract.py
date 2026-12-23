from collections.abc import Mapping
from typing import ClassVar

from iq_anaplan import plugin
from pydantic import JsonValue

from inceptiq_sdk.testkit import PluginContract

WORKSPACE = "8A80DA9C7D5E4F0A9B1C2D3E4F5A1000"


class TestContract(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {
        "app_url": "https://us1a.app.anaplan.com",
        "api_url": "https://api.anaplan.com",
        "client_id": "synthetic-client-7f3a",
    }
    scope: ClassVar[Mapping[str, JsonValue]] = {
        "resources": [
            f"{WORKSPACE}/C0A1000000000000000000000000C0A1",
            f"{WORKSPACE}/F0C2000000000000000000000000F0C2",
        ]
    }
