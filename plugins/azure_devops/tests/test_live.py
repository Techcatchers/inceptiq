"""Live mode against a synthetic Azure DevOps (``fake.py``): the PAT route and every
read (ADR 0019 §4 to §7). Unit tests: no database, no network; core's token source is
a stand-in that hands out the fake's tokens. The sign-in is ``test_sign_in.py``."""

import base64

import pytest
from iq_azure_devops import plugin
from iq_azure_devops.azure_devops import AzureDevopsConfig, AzureDevopsCredentials
from pydantic import SecretStr, ValidationError

from inceptiq_sdk import (
    AuthError,
    ConfigError,
    Connection,
    ModeNotSupported,
    Scope,
    UpstreamError,
)
from plugins.azure_devops.tests.fake import (
    CLIENT_ID,
    CLIENT_SECRET,
    DEVELOP_SHA,
    HEAD_SHA,
    ORG,
    PAT,
    WHO,
    FakeAzureDevops,
)

pytestmark = pytest.mark.anyio
COMP = f"{ORG}/Comp Planning/Comp Planning"
ENGINE = f"{ORG}/Comp Planning/payout-engine"


class Tokens:
    """Stands in for core's token source."""

    def __init__(self, ado: FakeAzureDevops) -> None:
        self._ado = ado
        self.current = SecretStr(str(ado.issue()["access_token"]))
        self.rejected: list[str] = []

    async def __call__(self, *, rejected: SecretStr | None = None) -> SecretStr:
        if rejected is not None:
            self.rejected.append(rejected.get_secret_value())
            self.current = SecretStr(str(self._ado.issue()["access_token"]))
        return self.current


async def by_pat(pat: str = PAT, org: str = ORG) -> Connection:
    return await plugin.connect(
        {"client_id": CLIENT_ID, "organization": org},
        {"client_secret": SecretStr(CLIENT_SECRET), "pat": SecretStr(pat)},
    )


async def signed_in(ado: FakeAzureDevops) -> tuple[Connection, Tokens]:
    tokens = Tokens(ado)
    connection = await plugin.connect(
        {"client_id": CLIENT_ID},
        {"client_secret": SecretStr(CLIENT_SECRET)},
        tokens=tokens,
    )
    return connection, tokens


async def verify(org: str = ORG, pat: str = PAT):
    return await plugin.verify_credentials(
        AzureDevopsConfig(client_id=CLIENT_ID, organization=org),
        AzureDevopsCredentials(
            client_secret=SecretStr(CLIENT_SECRET), pat=SecretStr(pat)
        ),
    )


# -- the PAT form (verify_credentials) -----------------------------------------


async def test_a_pat_is_verified_and_reads_as_its_user(ado: FakeAzureDevops) -> None:
    result = await verify()
    assert (result.external_id, result.account, result.tenant) == (
        WHO["authenticatedUser"]["id"],
        "Ada Kestrel",
        ORG,
    )
    assert result.config == {"organization": ORG}
    assert result.tokens is None
    assert result.manage_url == f"https://dev.azure.com/{ORG}/_usersSettings/tokens"
    basic = "Basic " + base64.b64encode(f":{PAT}".encode()).decode()
    assert {r.headers["authorization"] for r in ado.requests} == {basic}
    assert all(r.headers["x-tfs-fedauthredirect"] == "Suppress" for r in ado.requests)


async def test_an_unknown_org_is_the_organization_field(ado: FakeAzureDevops) -> None:
    with pytest.raises(ConfigError) as caught:
        await verify(org="no-such-org")
    assert caught.value.fields == ("organization",)


async def test_a_refused_pat_is_an_auth_error_naming_no_token(
    ado: FakeAzureDevops,
) -> None:
    with pytest.raises(AuthError) as caught:
        await verify(pat="expired-pat")
    assert "expired-pat" not in str(caught.value)
    with pytest.raises(AuthError):  # a PAT for another org
        await verify(org="kestrel-labs")


async def test_an_empty_form_names_its_fields(ado: FakeAzureDevops) -> None:
    with pytest.raises(ConfigError) as caught:
        await plugin.verify_credentials(
            AzureDevopsConfig(client_id=CLIENT_ID),
            AzureDevopsCredentials(client_secret=SecretStr(CLIENT_SECRET)),
        )
    assert caught.value.fields == ("organization", "pat")
    assert ado.requests == []


@pytest.mark.parametrize(
    ("given", "org"),
    [
        ("kestrel-co", "kestrel-co"),
        ("  kestrel-co ", "kestrel-co"),
        ("https://dev.azure.com/kestrel-co", "kestrel-co"),
        ("https://dev.azure.com/kestrel-co/Comp%20Planning/_git/x", "kestrel-co"),
    ],
)
def test_the_org_is_taken_from_a_pasted_url(given: str, org: str) -> None:
    assert (
        AzureDevopsConfig(client_id=CLIENT_ID, organization=given).organization == org
    )


@pytest.mark.parametrize(
    "given", ["", "https://github.com/kestrel-co", "kestrel co", "a/b", "-x"]
)
def test_a_bad_org_is_refused(given: str) -> None:
    with pytest.raises(ValidationError, match="organization"):
        AzureDevopsConfig(client_id=CLIENT_ID, organization=given)


# -- reads ---------------------------------------------------------------------


async def test_a_pat_reads_its_org_and_skips_disabled_repos(
    ado: FakeAzureDevops,
) -> None:
    connection = await by_pat()
    health = await connection.health()
    assert (health.ok, health.detail) == (True, "reads 1 organization")
    found = await connection.resources()
    assert [r.ref for r in found] == [
        f"{ORG}/Archive/scratch",
        COMP,
        ENGINE,
    ]  # old-rates is disabled
    comp = next(r for r in found if r.ref == COMP)
    assert comp.attrs == {
        "project_name": f"{ORG} / Comp Planning",
        "repo": "Comp Planning",
        "default_branch": "main",
        "web_url": f"https://dev.azure.com/{ORG}/Comp%20Planning/_git/Comp%20Planning",
    }
    await connection.aclose()


async def test_export_reads_each_repo_and_its_head(ado: FakeAzureDevops) -> None:
    connection = await by_pat()
    batch = await connection.export_config(
        Scope(resources=[COMP, ENGINE, f"{ORG}/Archive/scratch"])
    )
    versions = {n.ref: n.provenance.source_version for n in batch.nodes}
    assert versions == {
        COMP: HEAD_SHA,  # refs/heads/main, never the prefix match main-old
        ENGINE: DEVELOP_SHA,
        f"{ORG}/Archive/scratch": "never-pushed",  # an empty repo
    }
    raw = [r.url.raw_path for r in ado.requests if b"/refs" in r.url.raw_path]
    assert raw[0].startswith(b"/kestrel-co/Comp%20Planning/_apis/git/repositories/")
    await connection.aclose()


async def test_checkout_sends_the_pat_as_basic_in_the_header_only(
    ado: FakeAzureDevops,
) -> None:
    connection = await by_pat()
    found = await connection.checkout(COMP)
    assert found.clone_url == (
        f"https://dev.azure.com/{ORG}/Comp%20Planning/_git/Comp%20Planning"
    )
    assert found.sha == HEAD_SHA
    basic = base64.b64encode(f":{PAT}".encode()).decode()
    assert found.auth_header.get_secret_value() == f"Authorization: Basic {basic}"
    assert (found.owners_paths, found.noreply_domain) == ([], None)
    shown = f"{found!r} {found} {found.model_dump_json()}"
    assert PAT not in shown
    assert basic not in shown
    assert all(PAT not in str(r.url) for r in ado.requests)
    await connection.aclose()


async def test_an_empty_repo_has_nothing_to_check_out(ado: FakeAzureDevops) -> None:
    connection = await by_pat()
    with pytest.raises(UpstreamError, match="the repository is empty"):
        await connection.checkout(f"{ORG}/Archive/scratch")
    await connection.aclose()


async def test_a_sign_in_page_and_a_401_are_auth_errors(ado: FakeAzureDevops) -> None:
    connection = await by_pat()
    ado.sign_in_page = 203
    with pytest.raises(AuthError, match="203"):
        await connection.health()
    ado.sign_in_page = 200
    with pytest.raises(AuthError, match="not JSON"):
        await connection.health()
    ado.sign_in_page = None
    ado.pats = {}  # revoked
    with pytest.raises(AuthError):
        await connection.health()
    await connection.aclose()


async def test_an_org_that_refuses_a_signed_in_user_is_skipped_and_counted(
    ado: FakeAzureDevops,
) -> None:
    connection, tokens = await signed_in(ado)
    health = await connection.health()
    assert (health.ok, health.detail) == (True, "reads 2 organizations, 1 refused")
    refs = [r.ref for r in await connection.resources()]
    assert "kestrel-labs/Labs/handbook" in refs
    assert not any(ref.startswith("contoso-guest/") for ref in refs)
    assert tokens.rejected == []  # a refusing org never asks for a new token
    ado.refusing = set(ado.orgs)
    health = await connection.health()
    assert (health.ok, health.detail) == (False, "every organization refused access")
    ado.member_of = []
    assert (await connection.health()).detail.startswith("removed")
    await connection.aclose()


async def test_checkout_signed_in_sends_the_current_bearer(
    ado: FakeAzureDevops,
) -> None:
    connection, tokens = await signed_in(ado)
    refused = tokens.current.get_secret_value()
    ado.access_tokens.discard(refused)  # the first call refreshes: git gets the new one
    found = await connection.checkout(COMP)
    token = tokens.current.get_secret_value()
    assert token != refused
    assert found.auth_header.get_secret_value() == f"Authorization: Bearer {token}"
    assert token not in f"{found!r} {found.model_dump_json()}"
    await connection.aclose()


async def test_payload_drift_is_an_upstream_error_that_shows_no_input(
    ado: FakeAzureDevops,
) -> None:
    connection = await by_pat()
    ado.orgs[ORG] = [{"id": 7, "name": "s3cret"}]
    with pytest.raises(
        UpstreamError, match="unexpected repositories payload"
    ) as caught:
        await connection.resources()
    assert "s3cret" not in str(caught.value)
    await connection.aclose()


async def test_only_gets_reach_azure_devops(ado: FakeAzureDevops) -> None:
    connection = await by_pat()
    await connection.resources()
    await connection.checkout(COMP)
    await connection.aclose()
    assert {r.method for r in ado.requests} == {"GET"}
    assert {r.url.host for r in ado.requests} == {"dev.azure.com"}


async def test_a_recorded_connection_reads_but_has_nothing_to_clone() -> None:
    connection = await plugin.connect(
        {"client_id": CLIENT_ID, "organization": ORG, "mode": "recorded"}, {}
    )
    assert COMP in [r.ref for r in await connection.resources()]
    with pytest.raises(ModeNotSupported):
        await connection.checkout(COMP)


# -- line_url (ADR 0019 §7) ----------------------------------------------------

SHA = "0123456789abcdef0123456789abcdef01234567"
BASE = f"https://dev.azure.com/{ORG}/Comp%20Planning/_git/Comp%20Planning"
LINES = "lineStartColumn=1&lineEndColumn=1&lineStyle=plain"


@pytest.mark.parametrize(
    ("path", "start", "end", "want"),
    [
        (
            "app/rates.py",
            9,
            13,
            f"path=/app/rates.py&version=GC{SHA}&line=9&lineEnd=13&{LINES}",
        ),
        (
            "app/rates.py",
            9,
            None,
            f"path=/app/rates.py&version=GC{SHA}&line=9&lineEnd=9&{LINES}",
        ),
        ("app/rates.py", None, None, f"path=/app/rates.py&version=GC{SHA}"),
        (
            "docs/sales plan #2.md",
            1,
            1,
            f"path=/docs/sales%20plan%20%232.md&version=GC{SHA}&line=1&lineEnd=1&{LINES}",
        ),
    ],
)
def test_line_url_links_the_file_at_the_commit(
    path: str, start: int | None, end: int | None, want: str
) -> None:
    assert plugin.line_url(COMP, SHA, path, start, end) == f"{BASE}?{want}"


@pytest.mark.parametrize(
    ("ref", "sha"),
    [
        ("kestrel-co/billing", SHA),
        ("a/b/c/d", SHA),
        ("a//c", SHA),
        (COMP, "HEAD"),
        (COMP, SHA.upper()),
    ],
)
def test_line_url_is_none_when_it_cannot_link(ref: str, sha: str) -> None:
    assert plugin.line_url(ref, sha, "app/rates.py", 1, 2) is None
