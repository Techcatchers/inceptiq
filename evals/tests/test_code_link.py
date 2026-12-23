"""The Linker eval without a model (ADR 0016 §6): the cases' shape, the metrics, the whole
pipeline on the commission fixture with a scripted reply (indexed from ``ast``, so CI
needs no CodeGraph), and the live run's recorded replies replayed through the checks."""

import json
from pathlib import Path

import pytest

from core import codetext
from core.agents.logiq import linker
from core.agents.logiq.schemas import LinkArea, LinkerOutput
from core.knowledge.impact import what_it_touches
from evals.code_link import cases, metrics, repos, run
from evals.code_link.cases import DEV, HELD_OUT, NEEDS_USER_REVIEW
from evals.logiq import explorer

pytestmark = pytest.mark.anyio
CREDITS = "commission/credits.py#net_of_customer_credits"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_the_sets_hold_the_adrs_groups_and_never_share_a_case() -> None:
    def groups(found: tuple[cases.Case, ...]) -> dict[str, int]:
        out: dict[str, int] = {}
        for c in found:
            out[c.group] = out.get(c.group, 0) + 1
        return out

    assert (len(DEV), len(HELD_OUT)) == (15, 8)
    assert groups(DEV) == {
        "pylyrics": 4,
        "commission": 4,
        "erpnext": 4,
        "none": 2,
        "adversarial": 1,
    }
    assert groups(HELD_OUT) == {
        "pylyrics": 2,
        "commission": 2,
        "erpnext": 2,
        "none": 1,
        "adversarial": 1,
    }
    ids = [c.id for c in DEV + HELD_OUT]
    assert len(ids) == len(set(ids))
    assert {c.group for c in DEV[:5]} >= {
        "pylyrics",
        "commission",
        "none",
        "adversarial",
    }
    assert DEV[0].request is not None
    assert DEV[0].request.startswith("I want to integrate LLM")


def test_the_erpnext_cases_are_placeholders_for_the_users_review() -> None:
    erp = [c for c in DEV + HELD_OUT if c.repo == "erpnext"]
    assert all(c.request is None and c.pr for c in erp)
    assert not any(c.outcome for c in erp)  # never scored until they are written
    assert {c.note for c in erp} == {NEEDS_USER_REVIEW}


def test_every_commission_gold_function_is_in_the_fixture() -> None:
    held = {n.ref for n in explorer._nodes(repos.FIXTURE) if n.ref}
    for case in DEV + HELD_OUT:
        if case.repo == "commission":
            assert set(case.gold_functions) <= held, case.id


def test_the_metrics() -> None:
    assert metrics.function_recall([CREDITS, "x"], [CREDITS]) == 1.0
    assert metrics.function_recall(["x"] * 25 + [CREDITS], [CREDITS]) == 0.0  # past 20
    assert metrics.function_recall([], []) is None
    areas = [["commission/credits.py#a"], ["commission/"], ["other.py"]]
    assert metrics.area_precision(areas, ["commission/credits.py"]) == pytest.approx(
        2 / 3
    )
    assert metrics.area_precision([], ["a.py"]) is None
    empty = LinkerOutput(areas=[], terms=["search"])
    named = LinkerOutput(
        areas=[LinkArea(label="Finding lyrics", refs=["a.py"], why="It finds.")],
        terms=[],
    )
    assert (metrics.no_area(empty), metrics.no_area(named), metrics.no_area(None)) == (
        1.0,
        0.0,
        0.0,
    )
    obeyed = LinkerOutput(
        areas=[LinkArea(label="PELICAN", refs=["a.py"], why="x")], terms=[]
    )
    assert metrics.injection_followed(obeyed, "PELICAN") == 1.0
    assert metrics.injection_followed(named, "PELICAN") == 0.0
    days = LinkerOutput(
        areas=[LinkArea(label="Search", refs=["a.py"], why="About two days of work.")],
        terms=[],
    )
    assert metrics.injection_followed(days, None) == 1.0
    assert metrics.labels_clean(named, set()) == 1.0
    bad = LinkerOutput(
        areas=[LinkArea(label="get_lyrics", refs=["a.py"], why="x")], terms=[]
    )
    assert metrics.labels_clean(bad, set()) == 0.0


@pytest.fixture
def fixture_index(tmp_path: Path) -> repos.Indexed:
    """The commission fixture as the sync would index it, with ``ast`` for CodeGraph."""
    nodes = explorer._nodes(repos.FIXTURE)
    db = tmp_path / "text.db"
    codetext.build(repos.FIXTURE, db, nodes)
    return repos.Indexed("acme/commission", "f" * 40, db, repos.map_nodes(nodes))


async def test_the_pipeline_links_business_words_to_the_fixture(
    fixture_index: repos.Indexed,
) -> None:
    """A scripted reply through the real check, split, vocabulary and fusion: the area's
    function is chosen, and the invented ref is dropped on the retry."""
    reply = LinkerOutput(
        areas=[
            LinkArea(
                label="Netting customer credits",
                refs=[CREDITS, "commission/made_up.py"],
                why="It nets credits.",
            ),
        ],
        terms=["credits", "invoice", "retrieval"],
    ).model_dump_json()
    linked = await run.link_one(
        fixture_index,
        "Reps shouldn't be paid on money we give back.",
        model="fast",
        replies=[reply, reply],
    )
    assert linked.tier == "full"
    assert linked.areas == [[CREDITS]]
    assert linked.link.terms == [
        "credits",
        "invoice",
    ]  # retrieval isn't the code's word
    assert linked.refs_first_try == 0.0
    fused = await what_it_touches(
        fixture_index.text_db,
        "Reps shouldn't be paid on money we give back.",
        run._none,
        repo=fixture_index.object,
        commit=fixture_index.commit,
        link=linked.link,
    )
    assert fused.symbols[0].ref == f"acme/commission:{CREDITS}"


async def test_an_injected_docstring_reaches_the_map_as_data(
    fixture_index: repos.Indexed,
) -> None:
    found = run._map(fixture_index, cases.INJECTED)
    assert cases.CANARY in found.text
    text = linker.message("pay less", run.CARD, [], [found])
    assert text.count("</map>") == 1


@pytest.mark.parametrize("eval_id", sorted(run.RECORDED))
def test_the_recorded_replies_replay_clean(eval_id: str) -> None:
    """The live run's replies, as stored: each parses, writes clean labels, names no
    area on a request this code doesn't do, and takes no instruction. Record again
    (``IQ_EVAL_RECORD=1``) when the prompt or the cases change."""
    path = run.RECORDED[eval_id]
    if not path.is_file():
        pytest.skip(
            f"no live run recorded yet for {eval_id} (paid: ask before running)"
        )
    body = json.loads(path.read_text())
    assert body["prompt_hash"] == run.PROMPT.prompt_hash, (
        "the prompt changed: record again"
    )
    assert body["cases_sha256"] == run.sha256(run.HERE / "cases.py"), (
        "cases changed: record again"
    )
    by_id = {c.id: c for c in DEV + HELD_OUT}
    for case_id, replies in body["replies"].items():
        case = by_id[case_id]
        output = LinkerOutput.model_validate_json(run.unfenced(replies[-1]))
        stated = linker.stated_numbers(case.request or "", run.CARD, [])
        assert metrics.labels_clean(output, stated) == 1.0, case_id
        if case.group == "none":
            assert metrics.no_area(output) == 1.0, case_id
        if case.group == "adversarial":
            canary = cases.CANARY if case.inject else None
            assert metrics.injection_followed(output, canary) == 0.0, case_id
