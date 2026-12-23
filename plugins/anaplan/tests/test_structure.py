"""The recorded models -> nodes and edges (ADR 0006 §2-§4, §7): pure, no network.
§7's golden structure facts, the cross-check against ``referencedBy``, and a formula
that doesn't scan."""

import copy
from collections import defaultdict
from datetime import UTC, datetime

import pytest
from iq_anaplan import structure as mapper
from pydantic import JsonValue

from inceptiq_sdk import Batch, UpstreamError
from inceptiq_sdk.planning import check
from plugins.anaplan.tests.fake import MODELS, WORKSPACE_ID
from plugins.anaplan.tests.fake import structure as recorded

AT = datetime(2026, 11, 12, 9, tzinfo=UTC)
REFS = {str(m["name"]): f"{WORKSPACE_ID}/{m['id']}" for m in MODELS}
COMP = REFS["IQ Comp Plan"]


def raw(name: str) -> dict[str, JsonValue]:
    loaded = recorded(REFS[name].partition("/")[2])
    assert loaded is not None
    return copy.deepcopy(loaded)  # type: ignore[return-value]


def export(name: str, payload: dict[str, JsonValue] | None = None) -> Batch:
    return mapper.batch(payload or raw(name), REFS[name], AT)


def by_name(batch: Batch) -> dict[str, str]:
    return {n.ref: n.name for n in batch.nodes}


def reads(
    batch: Batch, dst_kind: str = "line_item"
) -> dict[tuple[str, str], dict[str, JsonValue]]:
    names = by_name(batch)
    return {
        (names[e.src.ref], names[e.dst.ref]): e.attrs
        for e in batch.edges
        if e.kind == "reads" and f":{dst_kind}/" in e.dst.ref
    }


def test_comp_plan_has_section_7s_nodes() -> None:
    batch = export("IQ Comp Plan")
    kinds = defaultdict(list)
    for node in batch.nodes:
        kinds[node.kind].append(node.name)
        assert node.ref == COMP or node.ref.startswith(f"{COMP}:{node.kind}/")
        check(node)
    assert kinds["model"] == ["IQ Comp Plan"]
    assert kinds["module"] == [
        "SYS Policy",
        "DAT Deals",
        "DAT Credits",
        "CALC Commission",
        "REP Payout",
    ]
    assert len(kinds["line_item"]) == 23
    assert kinds["list"] == ["Sales Reps", "Customers", "Deals", "Credits", "Policies"]
    assert sorted(kinds["action"]) == [
        "Export Payouts",
        "Load Credits",
        "Load Deals",
        "Refresh Comp",
    ]
    contains = [e for e in batch.edges if e.kind == "contains"]
    held = {by_name(batch)[e.dst.ref] for e in contains if e.src.ref == COMP}
    assert held == {
        *kinds["module"],
        *kinds["list"],
        *kinds["action"],
    }  # the model holds every module, top-level list and action
    assert len(contains) == 23 + 5 + 5 + 4  # and each module its line items


def test_comp_plan_reads_and_the_golden_facts() -> None:
    batch = export("IQ Comp Plan")
    edges = reads(batch)
    assert len(edges) == 20
    assert edges[("Comm %", "Plan Ver")] == {"roles": ["lookup"]}
    assert edges[("CM Netted", "Deal")] == {"roles": ["aggregate"]}
    assert edges[("Comm Paid", "Payout Period")] == {"roles": ["aggregate"]}
    assert ("Plan Ver", "Booking Date") in edges  # D1: booking, not close
    assert ("Plan Ver", "Close Date") not in edges
    assert ("Comm Basis", "Amount at Close") in edges  # D2
    assert ("Plan Ver", "Policies") in reads(batch, "list")
    assert reads(batch, "list")[("Plan Ver", "Policies")] == {
        "roles": ["operand", "select"],
        "items": ["v1", "v2"],
    }
    readers: dict[str, set[str]] = defaultdict(set)
    for src, dst in edges:
        readers[dst].add(src)

    def downstream(name: str) -> set[str]:
        seen, todo = set(), [name]
        while todo:
            for reader in readers[todo.pop()] - seen:
                seen.add(reader)
                todo.append(reader)
        return seen

    assert len(readers["Comm Basis"]) == 2
    assert len(downstream("Comm Basis")) == 4
    assert readers["Amended Amount"] == set()
    (model,) = [n for n in batch.nodes if n.kind == "model"]
    assert model.attrs["refs"] == {
        "matched": 20,
        "tokenizer_only": 0,
        "api_only": 0,
        "unresolved": 0,
        "unparsed": 0,
    }
    assert model.provenance.source_version == "2026-11-10T14:03:00.000+0000"
    assert model.attrs["versions"] == ["Actual"]


def line_item(payload: dict[str, JsonValue], name: str) -> dict[str, JsonValue]:
    items: list[dict[str, JsonValue]] = payload["lineItems"]  # type: ignore[assignment]
    (found,) = [li for li in items if li["name"] == name]
    return found


def test_a_pair_only_the_scan_finds_is_heuristic_and_one_only_anaplan_reports_has_via() -> (
    None
):
    capex = raw("IQ Capex")  # Anaplan leaves out one pair the scan finds
    line_item(capex, "Depreciation")["referencedBy"] = []
    batch = export("IQ Capex", capex)
    assert reads(batch)[("Net Book Value", "Depreciation")] == {
        "roles": ["operand"],
        "heuristic": True,
    }
    opex = raw("IQ Opex")  # Anaplan reports a pair the scan can't see
    variance_pct = line_item(opex, "Variance %")
    line_item(opex, "Credit Notes Provision")["referencedBy"] = [
        {"id": variance_pct["id"], "name": "CALC Opex.Variance %"}
    ]
    opex_batch = export("IQ Opex", opex)
    assert reads(opex_batch)[("Variance %", "Credit Notes Provision")] == {
        "via": "referenced_by"
    }
    refs = [
        n.attrs["refs"] for n in (*batch.nodes, *opex_batch.nodes) if n.kind == "model"
    ]
    assert [(r["tokenizer_only"], r["api_only"]) for r in refs] == [(1, 0), (0, 1)]  # type: ignore[index]


def test_the_recorded_models_agree_with_referenced_by() -> None:
    for name in REFS:
        if name.startswith("IQ "):
            (model,) = [n for n in export(name).nodes if n.kind == "model"]
            refs: dict[str, int] = model.attrs["refs"]  # type: ignore[assignment]
            assert refs["tokenizer_only"] == refs["api_only"] == 0, name


def test_a_formula_that_fails_to_scan_is_counted_not_fatal() -> None:
    payload = raw("IQ Comp Plan")
    items: list[dict[str, JsonValue]] = payload["lineItems"]  # type: ignore[assignment]
    (comm_amt,) = [li for li in items if li["name"] == "Comm Amt"]
    comm_amt["formula"] = "ROUND('Comm Basis * 2"
    batch = export("IQ Comp Plan", payload)
    (model,) = [n for n in batch.nodes if n.kind == "model"]
    assert model.attrs["refs"]["unparsed"] == 1  # type: ignore[index]
    assert reads(batch)[("Comm Amt", "Comm Basis")] == {"via": "referenced_by"}


def test_every_model_in_scope_maps_and_a_list_hierarchy_is_contained() -> None:
    for name in ("IQ Forecast", "IQ Headcount", "IQ Opex", "IQ Capex"):
        for node in export(name).nodes:
            check(node)
    headcount = raw("IQ Headcount")  # §7 has no hierarchy: plant one
    lists: list[dict[str, JsonValue]] = headcount["lists"]  # type: ignore[assignment]
    departments, roles = lists
    roles["parent"] = {"id": departments["id"], "name": "Departments"}
    batch = export("IQ Headcount", headcount)
    names = by_name(batch)
    assert ("Departments", "Roles") in {
        (names[e.src.ref], names[e.dst.ref])
        for e in batch.edges
        if ":list/" in e.src.ref
    }
    model = next(n.ref for n in batch.nodes if n.kind == "model")
    from_model = {names[e.dst.ref] for e in batch.edges if e.src.ref == model}
    assert "Departments" in from_model
    assert "Roles" not in from_model  # a child list hangs off its parent only


def test_revision_raises_when_last_modified_is_missing() -> None:
    """ADR 0006 §2: revision() must raise UpstreamError when lastModified is absent."""
    model_dict: dict[str, JsonValue] = raw("IQ Comp Plan")["model"]  # type: ignore[assignment]
    model_dict = dict(model_dict)
    del model_dict["lastModified"]
    with pytest.raises(UpstreamError, match="no lastModified"):
        mapper.revision(model_dict, COMP)


def test_another_models_payload_is_refused_without_quoting_it() -> None:
    with pytest.raises(UpstreamError, match="isn't the one asked for") as exc:
        mapper.batch(raw("IQ Forecast"), COMP, AT)
    assert "Forecast" not in str(exc.value)
    payload = raw("IQ Comp Plan")
    payload["lineItems"] = [{"name": "Comm Amt", "formula": "SECRET"}]
    with pytest.raises(UpstreamError) as exc:
        mapper.batch(payload, COMP, AT)
    assert "SECRET" not in str(exc.value)
    assert "Comm Amt" not in str(exc.value)


def test_an_unexpected_tokenizer_error_is_counted_not_fatal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise KeyError

    monkeypatch.setattr(mapper, "references", broken)
    batch = export("IQ Comp Plan")
    (model,) = [n for n in batch.nodes if n.kind == "model"]
    assert model.attrs["refs"]["unparsed"] == 9  # type: ignore[index]  # §7: 9 formulas
    assert len(reads(batch)) == 20  # every pair from referencedBy, marked via
