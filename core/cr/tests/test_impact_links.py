"""Cited lines link through the code plugin (ADR 0007 §6, AGENTS.md rule 9): the api
passes ``registry.line_url`` to the Impact view; core never builds a URL itself."""

import uuid

from core.cr import impact_view
from core.cr.snapshot import System
from core.cr.tests.fixture import bundle
from core.cr.tests.test_explore_units import CONN, NOTED, REPO, impact, row, symbol
from core.knowledge.impact import ImpactFile


def _system(commit: str | None) -> System:
    return System(
        connection_id=uuid.uuid4(),
        system="iq_code",
        object="acme/billing",
        state="done" if commit else "queued",
        commit=commit,
        error=None,
    )


def test_a_link_goes_through_the_plugin_at_the_snapshots_commit() -> None:
    calls: list[tuple[object, ...]] = []

    def line_url(*args: object) -> str:
        calls.append(args)
        return "https://example.test/blob"

    link = impact_view.linker(_system("a" * 40), line_url)
    assert link("basis.py", 4, 6) == "https://example.test/blob"
    assert calls == [("iq_code", "acme/billing", "a" * 40, "basis.py", 4, 6)]


def test_no_commit_or_no_plugin_link_means_no_url() -> None:
    assert impact_view.linker(_system("a" * 40), None)("basis.py", None, None) is None
    linked = impact_view.linker(_system(None), lambda *_: "https://example.test")  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert linked("basis.py", None, None) is None


def test_the_tab_links_each_file_and_each_cited_range() -> None:
    calls: list[tuple[object, ...]] = []

    def line_url(*args: object) -> str:
        calls.append(args)
        return f"https://example.test/{len(calls)}"

    found = bundle(explorations=[row(notes=NOTED)])
    out = impact_view.impact(found, line_url)
    assert out.files[0].url == "https://example.test/1"
    note = out.files[0].symbols[0].note
    assert note is not None
    assert note.url == "https://example.test/2"
    assert [c[3:] for c in calls] == [
        ("app/rates.py", None, None),
        ("app/rates.py", 1, 1),
    ]
    assert impact_view.impact(found).files[0].url is None  # no plugin link, no URL


def test_a_data_model_links_its_file_with_no_lines() -> None:
    calls: list[tuple[object, ...]] = []

    def line_url(*args: object) -> str:
        calls.append(args)
        return "https://example.test/model"

    model = ImpactFile(object=REPO, path="app/models.py", rank=1, why=[])
    held = impact(symbol("net", 1)).model_copy(update={"data_models": [model]})
    mapped = [{"connection_id": str(CONN), "impact": held.model_dump(mode="json")}]
    found = bundle(explorations=[row(impact=mapped)])
    out = impact_view.impact(found, line_url).data_models
    assert [(m.path, m.url) for m in out] == [
        ("app/models.py", "https://example.test/model")
    ]
    assert calls[-1][3:] == ("app/models.py", None, None)
    assert impact_view.impact(found).data_models[0].url is None
