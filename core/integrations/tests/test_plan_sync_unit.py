"""A planning model's sync, without a database (ADR 0006 §5): the batch check, the
reason codes, and the scope refused before any plugin call."""

import re
from datetime import UTC, datetime

import pytest

from core import llm
from core.db.rows import ConnectionRow, IntegrationScope
from core.integrations import plan_sync, sync_status
from core.integrations.registry import Registry
from core.integrations.tokens import ReconnectNeeded
from core.tests.planning import batch
from inceptiq_sdk import (
    Node,
    PluginContractError,
    Provenance,
    RateLimited,
    UpstreamError,
)

REF = "w1/m1"


def _row(*refs: str) -> ConnectionRow:
    return ConnectionRow.model_validate(
        {
            "id": "00000000-0000-0000-0000-000000000001",
            "org_id": "00000000-0000-0000-0000-000000000002",
            "project_id": "00000000-0000-0000-0000-000000000003",
            "plugin_id": "toy",
            "plugin_version": "0.1.0",
            "external_id": "u",
            "account": "a",
            "config": {},
            "scopes": [],
            "manage_url": None,
            "health": "ok",
            "health_detail": "",
            "checked_at": None,
            "resources": None,
            "resources_at": None,
            "created_by": "ada",
            "created_at": datetime.now(UTC),
            "tenant": None,
            "reconnect_requested_by": None,
            "reconnect_requested_at": None,
            "scope": IntegrationScope(resources=list(refs)),
            "enabled": True,
            "sync": {},
        }
    )


def test_a_good_batch_gives_the_model_nodes_version() -> None:
    assert plan_sync.checked(batch(REF, "2026-11-10T14:03"), REF) == "2026-11-10T14:03"


def test_a_node_of_another_model_is_refused() -> None:
    good = batch(REF, "v1")
    stray = batch("w1/m2", "v1").nodes[1]
    with pytest.raises(plan_sync.OutOfScopeError):
        plan_sync.checked(good.model_copy(update={"nodes": [*good.nodes, stray]}), REF)
    prefix = good.nodes[1].model_copy(update={"ref": f"{REF}x:module/a"})
    with pytest.raises(plan_sync.OutOfScopeError):
        plan_sync.checked(good.model_copy(update={"nodes": [*good.nodes, prefix]}), REF)


def test_a_batch_that_breaks_the_contract_is_refused() -> None:
    good = batch(REF, "v1")
    seen = Provenance(
        source_system="toy",
        source_ref=REF,
        source_version="v1",
        observed_at=datetime.now(UTC),
    )
    odd = Node(kind="symbol", ref=f"{REF}:x/1", name="n", provenance=seen)
    bad_attrs = good.nodes[-1].model_copy(update={"attrs": {"formula": 3}})
    no_model = good.model_copy(update={"nodes": good.nodes[1:]})
    for broken in (
        good.model_copy(update={"nodes": [*good.nodes, odd]}),
        good.model_copy(update={"nodes": [*good.nodes[:-1], bad_attrs]}),
        good.model_copy(update={"nodes": no_model.nodes, "edges": []}),
    ):
        with pytest.raises(PluginContractError):
            plan_sync.checked(broken, REF)


def test_a_twice_held_node_a_dangling_edge_or_a_second_model_is_refused() -> None:
    good = batch(REF, "v1")
    reads = next(e for e in good.edges if e.kind == "reads")
    dangling = reads.model_copy(
        update={"dst": reads.dst.model_copy(update={"ref": f"{REF}:line_item/zz"})}
    )
    second = good.nodes[0].model_copy(update={"ref": f"{REF}:model/2"})
    renamed = good.nodes[0].model_copy(update={"ref": f"{REF}:module/x"})
    for broken in (
        good.model_copy(update={"nodes": [*good.nodes, good.nodes[-1]]}),
        good.model_copy(update={"edges": [*good.edges, dangling]}),
        good.model_copy(update={"nodes": [*good.nodes, second]}),
        good.model_copy(update={"nodes": [renamed, *good.nodes[1:]]}),
    ):
        with pytest.raises(PluginContractError):
            plan_sync.checked(broken, REF)


def test_the_refs_counts_are_kept_only_as_counts() -> None:
    good = batch(REF, "v1")
    model = good.nodes[0]
    counted = model.model_copy(update={"attrs": {"refs": {"matched": 3}}})
    odd = model.model_copy(update={"attrs": {"refs": {"matched": "Comm Basis"}}})
    stats = plan_sync._stats  # pyright: ignore[reportPrivateUsage]
    assert stats(good.model_copy(update={"nodes": [counted, *good.nodes[1:]]}), REF, 0)[
        "refs"
    ] == {"matched": 3}
    assert (
        stats(good.model_copy(update={"nodes": [odd, *good.nodes[1:]]}), REF, 0)["refs"]
        is None
    )


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (
            UpstreamError(403, "x", reason="needs_workspace_admin"),
            "needs_workspace_admin",
        ),
        (UpstreamError(423, "x", reason="model_locked"), "model_locked"),
        (UpstreamError(422, "x", reason="model_archived"), "model_archived"),
        (UpstreamError(424, "x", reason="model_offline"), "model_offline"),
        (UpstreamError(500, "x", reason="anything else"), "upstream"),
        (UpstreamError(500, "x"), "upstream"),
        (RateLimited(5, "x"), "rate_limited"),
        (ReconnectNeeded("x"), "needs_reconnect"),
        (plan_sync.OutOfScopeError("x"), "out_of_scope"),
        (llm.EmbedError("x"), "embedding_failed"),
    ],
)
def test_reason_codes_and_their_fixed_texts(exc: Exception, code: str) -> None:
    assert plan_sync.reason(exc) == code
    failed = sync_status.failure("model", exc)
    assert (failed["status"], failed["reason"], failed["sha"]) == ("failed", code, None)
    assert "x" not in str(failed["error"]).split()  # never the plugin's message


@pytest.mark.anyio
async def test_an_out_of_scope_ref_never_reaches_the_plugin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def never(registry: Registry, row: ConnectionRow) -> None:
        raise AssertionError("the plugin was called")

    monkeypatch.setattr(plan_sync.service, "open_connection", never)
    with pytest.raises(plan_sync.OutOfScopeError):
        await plan_sync.sync_config(
            Registry.load((), {}), _row(REF), "w1/m9", None, embeddings=False
        )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_switching_embeddings_on_changes_the_mapper() -> None:
    """So every model is read (and embedded) once more when they're switched on."""
    assert plan_sync.mapper(embeddings=False) == plan_sync.MAPPER
    on = plan_sync.mapper(embeddings=True)
    assert re.fullmatch(rf"{re.escape(plan_sync.MAPPER)}\+embed:[0-9a-f]{{8}}", on)


def test_a_new_embedding_model_is_a_new_mapper(monkeypatch: pytest.MonkeyPatch) -> None:
    """So every model is read and re-embedded once, its text hashes new too."""
    before = plan_sync.mapper(embeddings=True)
    monkeypatch.setattr(llm, "embed_identity", lambda: "another/model")
    assert plan_sync.mapper(embeddings=True) != before
