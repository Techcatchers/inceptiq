"""Boot-time settings for the GitHub plugin (ADR 0003 §1 and §7): the real registry,
reading env as the app does. Every value is synthetic."""

import re

import pytest

from core.integrations import PluginLoadError, Registry

LIVE = {
    "IQ_PLUGIN_GITHUB_APP_SLUG": "inceptiq-dev",
    "IQ_PLUGIN_GITHUB_CLIENT_ID": "Iv23liSyntheticId",
    "IQ_PLUGIN_GITHUB_CLIENT_SECRET": "synthetic-client-secret",  # gitleaks:allow
}


def test_github_boots_with_the_three_keys_and_runs_live() -> None:
    assert Registry.load(["github"], LIVE).modes() == {"github": "live"}


def test_boot_names_every_missing_key() -> None:
    expected = (
        "plugin 'github' can't load: set IQ_PLUGIN_GITHUB_APP_SLUG, "
        "IQ_PLUGIN_GITHUB_CLIENT_ID, IQ_PLUGIN_GITHUB_CLIENT_SECRET in the "
        "environment (.env)"
    )
    with pytest.raises(PluginLoadError, match=f"^{re.escape(expected)}$"):
        Registry.load(["github"], {})
    blank = LIVE | {"IQ_PLUGIN_GITHUB_CLIENT_SECRET": ""}
    with pytest.raises(PluginLoadError, match="set IQ_PLUGIN_GITHUB_CLIENT_SECRET in"):
        Registry.load(["github"], blank)


@pytest.mark.parametrize(
    ("old", "error"),
    [
        ("IQ_PLUGIN_GITHUB_MODE", "IQ_PLUGIN_GITHUB_MODE is retired: remove this line"),
        (
            "IQ_PLUGIN_GITHUB_PRIVATE_KEY",
            "IQ_PLUGIN_GITHUB_PRIVATE_KEY isn't one of its settings: remove this line",
        ),
        (
            "IQ_PLUGIN_GITHUB_APP_ID",
            "IQ_PLUGIN_GITHUB_APP_ID isn't one of its settings",
        ),
        ("IQ_PLUGIN_GITHUB_INSTALLATION_ID", "isn't one of its settings"),
    ],
)
@pytest.mark.parametrize("value", ["", "live", "LS0tLS1CRUdJTg=="])
def test_the_retired_keys_fail_boot_even_when_empty(
    old: str, error: str, value: str
) -> None:
    with pytest.raises(PluginLoadError, match=re.escape(error)):
        Registry.load(["github"], LIVE | {old: value})


def test_a_disabled_plugins_keys_are_never_read() -> None:
    assert Registry.load([], {"IQ_PLUGIN_GITHUB_MODE": "live"}).modes() == {}
