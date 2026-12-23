"""Refusals by route, against the synthetic Azure DevOps (``fake.py``): a PAT stays in
its organization, a 403 to a PAT is an auth refusal, a signed-in user's per-org 401 is
retried once with a fresh token before it counts as refused, and the form's edges."""

import pytest
from iq_azure_devops import mapping, plugin
from iq_azure_devops.azure_devops import AzureDevopsConfig, AzureDevopsCredentials
from pydantic import SecretStr

from inceptiq_sdk import AuthError, ConfigError, Scope, UpstreamError
from plugins.azure_devops.tests.fake import (
    CLIENT_ID,
    CLIENT_SECRET,
    ORG,
    FakeAzureDevops,
)
from plugins.azure_devops.tests.test_live import by_pat, signed_in

pytestmark = pytest.mark.anyio
LABS = "kestrel-labs/Labs/handbook"


async def test_a_pat_reads_only_its_own_organizations_refs(
    ado: FakeAzureDevops,
) -> None:
    connection = await by_pat()
    with pytest.raises(ConfigError, match="another organization"):
        await connection.export_config(Scope(resources=[LABS]))
    with pytest.raises(ConfigError, match="another organization"):
        await connection.checkout(LABS)
    assert not any(r.url.path.startswith("/kestrel-labs/") for r in ado.requests)
    # the org's name is case-insensitive on Azure DevOps
    upper = f"{ORG.upper()}/Comp Planning/Comp Planning"
    with pytest.raises(UpstreamError, match="404"):  # past the check; the fake is
        await connection.checkout(upper)  # case-exact, Azure DevOps isn't
    await connection.aclose()


async def test_a_403_to_a_pat_is_an_auth_error(ado: FakeAzureDevops) -> None:
    connection = await by_pat()
    ado.pat_forbidden = True
    with pytest.raises(AuthError, match="403"):
        await connection.health()
    with pytest.raises(AuthError):
        await plugin.verify_credentials(
            AzureDevopsConfig(client_id=CLIENT_ID, organization=ORG),
            AzureDevopsCredentials(
                client_secret=SecretStr(CLIENT_SECRET),
                pat=SecretStr("synthetic-pat-0019"),
            ),
        )
    await connection.aclose()


async def test_a_signed_in_401_is_refreshed_once_then_counted_refused(
    ado: FakeAzureDevops,
) -> None:
    connection, tokens = await signed_in(ado)
    ado.unauthorized = {"kestrel-labs"}
    health = await connection.health()
    assert (health.ok, health.detail) == (True, "reads 1 organization, 2 refused")
    assert len(tokens.rejected) == 1  # one refresh for the 401, none for the 403
    refused = tokens.current.get_secret_value()
    ado.access_tokens.discard(refused)  # a token gone stale: the refresh recovers it
    ado.unauthorized = set()
    health = await connection.health()
    assert (health.ok, health.detail) == (True, "reads 2 organizations, 1 refused")
    await connection.aclose()


@pytest.mark.parametrize("pat", ["", "   ", "\t\n"])
async def test_a_blank_pat_is_the_missing_pat_field(
    ado: FakeAzureDevops, pat: str
) -> None:
    with pytest.raises(ConfigError) as caught:
        await plugin.verify_credentials(
            AzureDevopsConfig(client_id=CLIENT_ID, organization=ORG),
            AzureDevopsCredentials(
                client_secret=SecretStr(CLIENT_SECRET), pat=SecretStr(pat)
            ),
        )
    assert caught.value.fields == ("pat",)
    assert ado.requests == []


@pytest.mark.parametrize(
    ("given", "org"),
    [
        ("https://kestrel-co.visualstudio.com/", "kestrel-co"),
        ("https://Kestrel-Co.visualstudio.com/Comp%20Planning/_git/x", "Kestrel-Co"),
        ("kestrel-co.visualstudio.com", None),  # no scheme: not an address
        ("https://app.vssps.visualstudio.com/", None),
        ("https://visualstudio.com/", None),
    ],
)
def test_a_legacy_address_is_reduced_to_its_organization(
    given: str, org: str | None
) -> None:
    if org is None:
        with pytest.raises(ValueError):  # noqa: PT011 - the field's own words
            mapping.organization(given)
    else:
        assert mapping.organization(given) == org


@pytest.mark.parametrize("ref", ["./p/r", "o/../r", "o/p/..", "o/./r"])
def test_a_dot_part_is_never_a_ref(ref: str) -> None:
    assert mapping.split_ref(ref) is None
    assert plugin.line_url(ref, "0" * 40, "a.py", 1, 1) is None
