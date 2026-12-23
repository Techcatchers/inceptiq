"""Reading model structure live, against the synthetic Anaplan (ADR 0006 §1, §5, §8):
GET only, on the allow-list, the models in scope only, refusals as reason codes. No
network, no real tenant; every token made up."""

import importlib

import httpx
import pytest
from iq_anaplan.source import LiveSource, allowed

from inceptiq_sdk import PluginContractError, RateLimited, Scope, UpstreamError
from inceptiq_sdk.http import HttpClient
from plugins.anaplan.tests.fake import (
    API_URL,
    MODELS,
    WORKSPACE_ID,
    FakeAnaplan,
    structure,
)
from plugins.anaplan.tests.test_live import connect

pytestmark = pytest.mark.anyio
W = WORKSPACE_ID
COMP, OTHER = "C0A1000000000000000000000000C0A1", "B0D6000000000000000000000000D606"
IN_SCOPE = [f"{W}/{m['id']}" for m in MODELS if str(m["name"]).startswith("IQ ")]
sdk_http = importlib.import_module("inceptiq_sdk.http")


def names(model_id: str) -> set[str]:
    raw = structure(model_id)
    assert raw is not None
    found = {str(li["name"]) for li in raw["lineItems"]}  # type: ignore[attr-defined]
    return found | {str(li["formula"]) for li in raw["lineItems"] if li["formula"]}  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("path", "ok"),
    [
        (f"/2/0/models/{COMP}", True),
        (f"/2/0/models/{COMP}/lineItems", True),
        (f"/2/0/workspaces/{W}/models/{COMP}/lists/101100000001", True),
        (f"/2/0/workspaces/{W}/models/{COMP}/modelCalendar", True),
        (f"/2/0/models/{OTHER}/modules", False),  # another model
        (f"/2/0/workspaces/ABC/models/{COMP}/lists", False),  # another workspace
        (f"/2/0/workspaces/{W}/models/{COMP}/lists/101100000001/items", False),
        (f"/2/0/models/{COMP}/views/1/data", False),
        (f"/2/0/models/{COMP}/readRequests", False),
        (f"/2/0/workspaces/{W}/models/{COMP}/imports/112100000001/tasks", False),
        (f"/2/0/workspaces/{W}/models/{COMP}/files", False),
        (f"/2/0/models/{COMP}/../{OTHER}", False),
        (f"/2/0/models/{COMP}?x=1", False),
        # ADR 0006 §1: paths with %2F, //, fragment or trailing slash are refused
        (f"/2/0/models/{COMP}%2F/modules", False),
        (f"/2/0/models//{COMP}/modules", False),
        (f"/2/0/models/{COMP}#frag", False),
        (f"/2/0/models/{COMP}/modules/", False),
        # IDs with different case are refused
        (f"/2/0/models/{COMP.lower()}/modules", False),
        (f"/2/0/workspaces/{W.lower()}/models/{COMP}/lists", False),
    ],
)
def test_the_allow_list(path: str, *, ok: bool) -> None:
    assert allowed(path, (W, COMP)) is ok


async def test_a_refused_path_is_never_sent(anaplan: FakeAnaplan) -> None:
    connection, tokens = await connect(anaplan)
    source = LiveSource(HttpClient(API_URL))
    for path in (f"/2/0/models/{OTHER}", f"/2/0/models/{COMP}/views/1/data"):
        with pytest.raises(PluginContractError, match="allow-list"):
            await source.get(tokens, path, model=(W, COMP))
    with pytest.raises(PluginContractError):  # a model path needs the model it may name
        await source.get(tokens, f"/2/0/models/{COMP}")
    assert anaplan.requests == []
    await connection.aclose()


async def test_export_reads_only_the_models_in_scope_with_get(
    anaplan: FakeAnaplan,
) -> None:
    connection, _ = await connect(anaplan)
    batch = await connection.export_config(Scope(resources=IN_SCOPE))
    models = [n for n in batch.nodes if n.kind == "model"]
    assert [n.name for n in models] == [
        f"IQ {m}" for m in ("Comp Plan", "Forecast", "Headcount", "Opex", "Capex")
    ]
    assert {r.method for r in anaplan.requests} == {"GET"}
    scoped = [(W, ref.partition("/")[2]) for ref in IN_SCOPE]
    api = [r.url.path for r in anaplan.requests]
    assert all(any(allowed(path, model) for model in scoped) for path in api)
    assert not [r for r in anaplan.requests if OTHER in str(r.url)]
    assert not [n for n in batch.nodes if OTHER in n.ref]
    comp = [r for r in anaplan.requests if COMP in r.url.path]
    assert len(comp) == 10 + 5  # ten fixed calls, one per list
    await connection.aclose()


async def test_revision_is_one_request_for_last_modified(anaplan: FakeAnaplan) -> None:
    connection, _ = await connect(anaplan)
    assert await connection.revision(f"{W}/{COMP}") == "2026-11-10T14:03:00.000+0000"
    (request,) = anaplan.requests
    assert (request.url.path, request.url.params["modelDetails"]) == (
        f"/2/0/models/{COMP}",
        "true",
    )
    with pytest.raises(UpstreamError):  # a ref that isn't two plain IDs
        await connection.revision(f"{W}/../{OTHER}")
    await connection.aclose()


def refusal(status: int, body: object = None) -> httpx.Response:
    return httpx.Response(status, json=body or {"status": {"code": status}})


@pytest.mark.parametrize(
    ("call", "answer", "reason"),
    [
        ("modules", refusal(403), "needs_workspace_admin"),
        ("modules", refusal(404), "model_not_open"),
        ("modules", refusal(200, {"modules": []}), "no_modules_readable"),
        ("lineItems", refusal(403), "needs_workspace_admin"),
        ("model", refusal(423), "model_locked"),
        ("modules", refusal(422), "model_archived"),
        ("model", refusal(424), "model_offline"),
        ("imports", refusal(403), None),  # P5 states no role: a plain upstream error
        ("imports", refusal(404), "model_not_open"),  # a model the login can't open
    ],
)
async def test_refusals_are_reason_codes_and_quote_nothing(
    anaplan: FakeAnaplan, call: str, answer: httpx.Response, reason: str | None
) -> None:
    connection, tokens = await connect(anaplan)
    anaplan.refuse[call] = answer
    with pytest.raises(UpstreamError) as exc:
        await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    assert exc.value.reason == reason
    text = str(exc.value)
    for secret in {tokens.current.get_secret_value(), *names(COMP)}:
        assert secret not in text
    await connection.aclose()


async def test_a_non_retried_5xx_is_a_plain_upstream_error(
    anaplan: FakeAnaplan,
) -> None:
    """P8: a 500 is not retried and carries no reason code (unlike model states)."""
    connection, _ = await connect(anaplan)
    anaplan.refuse["modules"] = refusal(500)
    with pytest.raises(UpstreamError) as exc:
        await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    assert exc.value.reason is None
    await connection.aclose()


async def test_a_429_waits_for_retry_after(
    anaplan: FakeAnaplan, monkeypatch: pytest.MonkeyPatch
) -> None:
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(sdk_http, "_sleep", sleep)
    connection, _ = await connect(anaplan)
    anaplan.refuse["modules"] = httpx.Response(429, headers={"Retry-After": "7"})
    batch = await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    assert slept == [7.0]
    assert batch.nodes
    anaplan.refuse["modules"] = httpx.Response(429, headers={"Retry-After": "600"})
    with pytest.raises(RateLimited):
        await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    await connection.aclose()


@pytest.mark.parametrize("bad", ["../items", "101\n", 7])
async def test_a_list_id_that_isnt_plain_is_refused_before_use(
    anaplan: FakeAnaplan, bad: object
) -> None:
    connection, _ = await connect(anaplan)
    body = {"meta": {"paging": {"totalSize": 1}}, "lists": [{"id": bad, "name": "X"}]}
    anaplan.refuse["lists"] = httpx.Response(200, json=body)
    with pytest.raises(UpstreamError, match="isn't a plain ID"):
        await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    assert not [r for r in anaplan.requests if "/lists/" in r.url.path]
    await connection.aclose()


@pytest.mark.parametrize("call", ["actions", "imports", "exports", "processes"])
async def test_a_success_without_its_list_is_an_empty_list(
    anaplan: FakeAnaplan, call: str
) -> None:
    """Anaplan leaves an empty list out of a 200 (seen on the real tenant)."""
    connection, _ = await connect(anaplan)
    anaplan.refuse[call] = httpx.Response(
        200, json={"meta": {}, "status": {"code": 200, "message": "Success"}}
    )
    batch = await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    assert batch.nodes  # the model still maps
    await connection.aclose()


async def test_an_answer_without_its_list_or_a_success_is_still_an_error(
    anaplan: FakeAnaplan,
) -> None:
    connection, _ = await connect(anaplan)
    anaplan.refuse["actions"] = httpx.Response(200, json={"meta": {}})
    with pytest.raises(UpstreamError, match="no actions list"):
        await connection.export_config(Scope(resources=[f"{W}/{COMP}"]))
    await connection.aclose()
