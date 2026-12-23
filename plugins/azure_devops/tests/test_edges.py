"""QA edges for ADR 0019, on the synthetic Azure DevOps
(``fake.py``): the refs filter's exact pick whatever the order, a branch with no head,
names that need quoting, refs as labels, and no PAT or token in any log line,
exception, repr or URL. Unit tests: no database, no network."""

import base64
import json
import traceback

import pytest
from iq_azure_devops import mapping, plugin
from iq_azure_devops.azure_devops import AzureDevopsConfig, AzureDevopsCredentials
from pydantic import JsonValue, SecretStr

from core.logging import captured
from inceptiq_sdk import AuthError, Connection, Scope, UpstreamError
from plugins.azure_devops.tests.fake import (
    CLIENT_ID,
    CLIENT_SECRET,
    HEAD_SHA,
    ORG,
    PAT,
    FakeAzureDevops,
)
from plugins.azure_devops.tests.test_live import signed_in

pytestmark = pytest.mark.anyio
COMP = f"{ORG}/Comp Planning/Comp Planning"
BASIC = base64.b64encode(f":{PAT}".encode()).decode()


async def by_pat(pat: str = PAT) -> Connection:
    return await plugin.connect(
        {"client_id": CLIENT_ID, "organization": ORG},
        {"client_secret": SecretStr(CLIENT_SECRET), "pat": SecretStr(pat)},
    )


def repo_payload(name: str, project: str, branch: str | None) -> dict[str, object]:
    return {
        "id": f"id-{name}",
        "name": name,
        "project": {"id": f"p-{project}", "name": project},
        "defaultBranch": branch,
        "isDisabled": False,
    }


class Refusing(set[str]):
    """An access-token set that takes nothing: the fresh token is refused too."""

    def add(self, element: str) -> None:
        del element


def told(exc: BaseException) -> str:
    """Everything an exception can show: message, repr, chain and traceback."""
    return "".join(traceback.format_exception(exc)) + repr(exc) + repr(exc.args)


# -- the refs filter is a prefix match (ADR 0019 §4) ---------------------------


async def test_the_exact_branch_wins_even_when_its_prefix_match_comes_first(
    ado: FakeAzureDevops,
) -> None:
    ado.heads = {"refs/heads/main-old": "0" * 40, "refs/heads/main": HEAD_SHA}
    connection = await by_pat()
    (node,) = (await connection.export_config(Scope(resources=[COMP]))).nodes
    assert node.provenance.source_version == HEAD_SHA
    assert (await connection.checkout(COMP)).sha == HEAD_SHA
    await connection.aclose()


async def test_only_a_prefix_match_is_no_head_and_nothing_to_clone(
    ado: FakeAzureDevops,
) -> None:
    ado.heads = {"refs/heads/main-old": "0" * 40, "refs/heads/mainline": "1" * 40}
    connection = await by_pat()
    (node,) = (await connection.export_config(Scope(resources=[COMP]))).nodes
    assert node.provenance.source_version == "never-pushed"
    with pytest.raises(UpstreamError, match="the repository is empty"):
        await connection.checkout(COMP)
    await connection.aclose()


@pytest.mark.parametrize(
    "payload",
    [
        {"value": []},
        {"value": [{"name": "refs/heads/main", "objectId": "HEAD"}]},
        {"value": [{"name": "refs/heads/main", "objectId": "A" * 40}]},
    ],
)
def test_a_head_that_isnt_40_lower_hex_is_none(payload: JsonValue) -> None:
    assert mapping.head(payload, "main") is None


async def test_a_default_branch_with_a_slash_is_read_whole(
    ado: FakeAzureDevops,
) -> None:
    sha = "abcd" * 10
    ado.orgs[ORG] = [repo_payload("rates", "Comp Planning", "refs/heads/release/fy27")]
    ado.heads = {"refs/heads/release/fy27": sha, "refs/heads/release/fy27-rc": "1" * 40}
    connection = await by_pat()
    (found,) = await connection.resources()
    assert found.attrs["default_branch"] == "release/fy27"
    assert (await connection.checkout(found.ref)).sha == sha
    filters = [
        r.url.params.get("filter") for r in ado.requests if r.url.params.get("filter")
    ]
    assert filters == ["heads/release/fy27"]
    await connection.aclose()


async def test_an_empty_repo_has_a_null_branch_and_is_still_listed(
    ado: FakeAzureDevops,
) -> None:
    ado.orgs[ORG] = [repo_payload("blank", "Comp Planning", None)]
    connection = await by_pat()
    (found,) = await connection.resources()
    assert (found.ref, found.attrs["default_branch"]) == (
        f"{ORG}/Comp Planning/blank",
        None,
    )
    with pytest.raises(UpstreamError, match="the repository is empty"):
        await connection.checkout(found.ref)
    assert not any("/refs" in r.url.path for r in ado.requests)  # no refs call
    await connection.aclose()


# -- names that need quoting, and refs as labels -------------------------------


async def test_names_with_spaces_and_url_characters_are_one_segment_each(
    ado: FakeAzureDevops,
) -> None:
    ado.orgs[ORG] = [repo_payload("R&D #1 (old)", "Sales Ops 50%", "refs/heads/main")]
    connection = await by_pat()
    (found,) = await connection.resources()
    assert found.ref == f"{ORG}/Sales Ops 50%/R&D #1 (old)"
    assert found.attrs["project_name"] == f"{ORG} / Sales Ops 50%"
    checkout = await connection.checkout(found.ref)
    assert checkout.clone_url == (
        f"https://dev.azure.com/{ORG}/Sales%20Ops%2050%25/_git/R%26D%20%231%20%28old%29"
    )
    raw = [r.url.raw_path for r in ado.requests if b"/refs" in r.url.raw_path]
    assert raw == [
        b"/kestrel-co/Sales%20Ops%2050%25/_apis/git/repositories/"
        b"R%26D%20%231%20%28old%29/refs?api-version=7.1&filter=heads%2Fmain"
    ]
    url = plugin.line_url(found.ref, HEAD_SHA, "a b/c#d.py", 3, None)
    assert url is not None
    assert url.startswith(checkout.clone_url + "?path=/a%20b/c%23d.py&")
    await connection.aclose()


async def test_the_same_repo_name_in_two_projects_is_two_resources(
    ado: FakeAzureDevops,
) -> None:
    ado.orgs[ORG] = [
        repo_payload("rates", "Comp Planning", "refs/heads/main"),
        repo_payload("rates", "Sales Ops", "refs/heads/main"),
    ]
    connection = await by_pat()
    refs = [r.ref for r in await connection.resources()]
    assert refs == [f"{ORG}/Comp Planning/rates", f"{ORG}/Sales Ops/rates"]
    await connection.aclose()


async def test_an_org_with_no_repos_is_healthy_and_lists_nothing(
    ado: FakeAzureDevops,
) -> None:
    ado.orgs[ORG] = []
    connection = await by_pat()
    assert (await connection.health()).ok
    assert await connection.resources() == []
    await connection.aclose()


# -- no PAT or token anywhere but the Authorization header ---------------------


async def test_a_pat_is_never_logged_raised_or_put_in_a_url(
    ado: FakeAzureDevops,
) -> None:
    failures: list[BaseException] = []
    with captured() as lines:
        connection = await by_pat()
        await connection.health()
        await connection.resources()
        await connection.export_config(Scope(resources=[COMP]))
        checkout = await connection.checkout(COMP)
        ado.pats = {}  # revoked
        for call in (connection.health, connection.resources):
            with pytest.raises(AuthError) as caught:
                await call()
            failures.append(caught.value)
        with pytest.raises(AuthError) as caught:
            await connection.checkout(COMP)
        failures.append(caught.value)
        ado.sign_in_page = 203
        with pytest.raises(AuthError) as caught:
            await connection.health()
        failures.append(caught.value)
        await connection.aclose()
    shown = json.dumps(lines, default=str) + "".join(told(e) for e in failures)
    shown += f"{checkout!r} {checkout} {checkout.model_dump_json()} {connection!r}"
    for secret in (PAT, BASIC):
        assert secret not in shown
    assert all(PAT not in str(r.url) and BASIC not in str(r.url) for r in ado.requests)


async def test_a_bearer_is_never_logged_or_raised(ado: FakeAzureDevops) -> None:
    connection, tokens = await signed_in(ado)
    first = tokens.current.get_secret_value()
    with captured() as lines:
        await connection.health()
        await connection.resources()
        checkout = await connection.checkout(COMP)
        ado.access_tokens = Refusing()  # every token refused, the fresh one too
        with pytest.raises(AuthError) as caught:
            await connection.checkout(COMP)
        await connection.aclose()
    shown = json.dumps(lines, default=str) + told(caught.value)
    shown += f"{checkout!r} {checkout.model_dump_json()}"
    for token in (first, tokens.current.get_secret_value(), *tokens.rejected):
        assert token not in shown
    assert all("eyJ" not in str(r.url) for r in ado.requests)


async def test_a_refused_refresh_names_neither_token_nor_secret(
    ado: FakeAzureDevops,
) -> None:
    ado.refuse_refresh = True
    with captured() as lines, pytest.raises(AuthError) as caught:
        await plugin.refresh_tokens(
            AzureDevopsConfig(client_id=CLIENT_ID),
            AzureDevopsCredentials(client_secret=SecretStr(CLIENT_SECRET)),
            refresh_token=SecretStr("0.AR.synthetic.dead"),
        )
    shown = json.dumps(lines, default=str) + told(caught.value)
    assert "0.AR.synthetic.dead" not in shown
    assert CLIENT_SECRET not in shown
