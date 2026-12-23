"""Boot-time settings for the Jira plugin (ADR 0011 §1, ADR 0003 §1). Synthetic values."""

import re

import pytest
from iq_jira import oauth

from core.integrations import PluginLoadError, Registry

LIVE = {
    "IQ_PLUGIN_JIRA_CLIENT_ID": "synthetic-jira-client-4c2e",
    "IQ_PLUGIN_JIRA_CLIENT_SECRET": "jcs-synthetic-71d0",  # gitleaks:allow
}


def test_jira_boots_with_its_two_keys_and_runs_live() -> None:
    assert Registry.load(["jira"], LIVE).modes() == {"jira": "live"}


def test_boot_names_every_missing_key() -> None:
    with pytest.raises(PluginLoadError, match=re.escape(f"set {', '.join(LIVE)} in")):
        Registry.load(["jira"], {})


def test_the_manifest_lists_the_scopes_the_consent_page_asks_for() -> None:
    """The store tile shows the manifest's scopes, and the app's own permissions in
    Atlassian's console must match them: the two lists can't drift."""
    registry = Registry.load(["jira"], LIVE)
    (manifest,) = [m for m in registry.manifests() if m.id == "jira"]
    assert manifest.scopes.required == oauth.SCOPES


def test_a_client_id_with_odd_characters_fails_boot() -> None:
    with pytest.raises(PluginLoadError, match="client_id"):
        Registry.load(["jira"], LIVE | {"IQ_PLUGIN_JIRA_CLIENT_ID": "a b&c"})
