"""Boot-time settings for the Azure DevOps plugin (ADR 0019 §1): the real registry,
reading env as the app does. Every value is synthetic."""

import re

import pytest

from core.integrations import PluginLoadError, Registry
from inceptiq_sdk import ModeNotSupported, VerbNotSupported

LIVE = {
    "IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID": "00000000-0000-4000-8000-0000000000a1",
    "IQ_PLUGIN_AZURE_DEVOPS_CLIENT_SECRET": "synthetic-client-secret",  # gitleaks:allow
}


def test_it_boots_with_the_two_keys_and_runs_live() -> None:
    assert Registry.load(["azure_devops"], LIVE).modes() == {"azure_devops": "live"}


def test_it_boots_with_the_two_keys_and_offers_sign_in() -> None:
    assert Registry.load(["azure_devops"], LIVE).signs_in("azure_devops")


def test_with_neither_key_it_boots_for_tokens_alone() -> None:
    plugins = Registry.load(["azure_devops"], {})
    assert plugins.modes() == {"azure_devops": "live"}
    assert not plugins.signs_in("azure_devops")


@pytest.mark.parametrize("key", sorted(LIVE))
def test_one_key_of_the_pair_fails_boot(key: str) -> None:
    expected = (
        "set both IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID and _CLIENT_SECRET for "
        "Microsoft sign-in, or neither for the token route alone"
    )
    with pytest.raises(PluginLoadError, match=re.escape(expected)):
        Registry.load(["azure_devops"], {key: LIVE[key]})


@pytest.mark.anyio
async def test_without_the_app_the_sign_in_isnt_offered() -> None:
    plugins = Registry.load(["azure_devops"], {})
    with pytest.raises(ModeNotSupported):
        plugins.secret_digest("azure_devops")
    with pytest.raises(VerbNotSupported, match="Microsoft sign-in isn't set up"):
        await plugins.begin_connect(
            "azure_devops", state="s", redirect_uri="https://iq.example/cb"
        )


def test_a_plugin_not_enabled_signs_in_nowhere() -> None:
    assert not Registry.load([], {}).signs_in("azure_devops")


@pytest.mark.parametrize(
    "tenant", ["organizations", "11111111-0000-4000-8000-00000000abcd"]
)
def test_the_sign_in_tenant_is_organizations_or_a_tenant_id(tenant: str) -> None:
    env = LIVE | {"IQ_PLUGIN_AZURE_DEVOPS_SIGN_IN_TENANT": tenant}
    assert Registry.load(["azure_devops"], env).modes() == {"azure_devops": "live"}


@pytest.mark.parametrize(
    "tenant", ["common", "consumers", "kestrel.example", "ORGANIZATIONS"]
)
def test_any_other_sign_in_tenant_fails_boot(tenant: str) -> None:
    env = LIVE | {"IQ_PLUGIN_AZURE_DEVOPS_SIGN_IN_TENANT": tenant}
    with pytest.raises(PluginLoadError, match="sign_in_tenant"):
        Registry.load(["azure_devops"], env)


@pytest.mark.parametrize(
    "key", ["IQ_PLUGIN_AZURE_DEVOPS_PAT", "IQ_PLUGIN_AZURE_DEVOPS_ORGANIZATION"]
)
def test_the_pat_route_never_comes_from_env(key: str) -> None:
    with pytest.raises(PluginLoadError, match="comes from a stored connection"):
        Registry.load(["azure_devops"], LIVE | {key: "x"})
