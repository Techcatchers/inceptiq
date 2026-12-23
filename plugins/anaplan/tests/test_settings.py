"""Boot-time settings for the Anaplan plugin (ADR 0003 §1 and §7). Synthetic values."""

import re

import pytest

from core.integrations import PluginLoadError, Registry

LIVE = {
    "IQ_PLUGIN_ANAPLAN_APP_URL": "https://us1a.app.anaplan.com",
    "IQ_PLUGIN_ANAPLAN_API_URL": "https://api.anaplan.com",
    "IQ_PLUGIN_ANAPLAN_CLIENT_ID": "synthetic-client-7f3a",
    "IQ_PLUGIN_ANAPLAN_CLIENT_SECRET": "cs-synthetic-9b21",  # gitleaks:allow
}


def test_anaplan_boots_with_its_four_keys_and_runs_live() -> None:
    assert Registry.load(["anaplan"], LIVE).modes() == {"anaplan": "live"}


def test_boot_names_every_missing_key() -> None:
    keys = ", ".join(LIVE)
    with pytest.raises(PluginLoadError, match=re.escape(f"set {keys} in")):
        Registry.load(["anaplan"], {})


@pytest.mark.parametrize(
    "url", ["https://anaplan.com.evil.io", "http://api.anaplan.com"]
)
def test_a_host_off_anaplan_com_fails_boot(url: str) -> None:
    with pytest.raises(
        PluginLoadError, match=r"api_url: Value error, must be an https URL"
    ):
        Registry.load(["anaplan"], LIVE | {"IQ_PLUGIN_ANAPLAN_API_URL": url})
