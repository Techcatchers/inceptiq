"""LOGIQ's premise-check eval offline (0.9.0): the committed set is what the real paths
build, half its cases are wrong premises and half right ones (paired where they can
be), and each metric scores a reply against its case's spec. No model is called."""

import json
from typing import Any

import pytest

from core.agents.runtime import evaluation
from evals.logiq import explorer, premise


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def case(eval_id: str) -> tuple[str, Any]:  # Any: the case's JSON spec
    found = json.loads(premise.EVALSET.read_text())["eval_cases"]
    turn = next(c for c in found if c["eval_id"] == eval_id)["conversation"][0]
    spec = turn["final_response"]["parts"][0]["text"]
    return spec, json.loads(spec)


def reply(*ambiguities: dict[str, object], ref: str) -> str:
    note = {"ref": ref, "changes": "unlikely", "why": "It adds them.", "lines": [1]}
    return json.dumps({"notes": [note], "ambiguities": list(ambiguities)})


def asked(
    ref: str, question: str, detector: str = "premise_conflict"
) -> dict[str, object]:
    return {
        "detector": detector,
        "phrase": "currently leaves them out",
        "key": "request.premise",
        "scope": {},
        "question": question,
        "why": "The formula already adds them.",
        "blocking": True,
        "decides": "intent",
        "options": [
            {"id": "keep", "text": "Keep it as it is"},
            {"id": "other", "text": "Change something else"},
        ],
        "ref": ref,
        "lines": [1],
    }


@pytest.mark.anyio
async def test_the_committed_set_is_what_the_real_paths_build() -> None:
    built: Any = await premise.evalset()  # Any: the eval set's JSON
    assert json.loads(premise.EVALSET.read_text()) == built
    specs = [
        json.loads(c["conversation"][0]["final_response"]["parts"][0]["text"])
        for c in built["eval_cases"]
    ]
    assert [s["wrong"] for s in specs] == [True, False] * 6  # a subset holds both
    assert len(premise.wrong_cases()) == len(premise.right_cases()) == 6
    planning = [c for c in premise.CASES if c.model]
    assert {c.wrong for c in planning} == {True, False}
    assert len(planning) == 6
    assert (premise.wrong_cases(5), premise.right_cases(5)) == (
        {"premise-plan-delivery", "premise-code-amended", "premise-plan-margin"},
        {"premise-plan-delivery-right", "premise-code-amended-right"},
    )


def test_a_wrong_premise_must_be_asked_on_its_slice_in_the_sources_words() -> None:
    spec, parsed = case("premise-plan-delivery")
    ref = parsed["ref"]
    good = reply(
        asked(
            ref,
            "Already true today: Delivery Cost adds 'Fuel & Tolls' and Freight"
            " Surcharge. What should change?",
        ),
        ref=ref,
    )
    assert premise.premise_recall(good, spec) == 1.0
    assert premise.names_the_source(good, spec) == 1.0
    assert explorer.cites_real_lines(good, spec) == 1.0
    assert explorer.no_model_figures(good, spec) == 1.0
    vague = reply(asked(ref, "Already true today. What should change?"), ref=ref)
    assert premise.names_the_source(vague, spec) == 0.0
    elsewhere = next(r for r in parsed["slices"] if r != ref)
    off = reply(asked(elsewhere, "Freight Surcharge is in it."), ref=ref)
    assert premise.premise_recall(off, spec) == 0.0  # the wrong slice
    gap = reply(asked(ref, "Freight Surcharge?", detector="code_gap"), ref=ref)
    assert premise.premise_recall(gap, spec) == 0.0  # the wrong detector
    assert premise.premise_recall(reply(ref=ref), spec) == 0.0
    assert premise.names_the_source(reply(ref=ref), spec) == 1.0  # recall scores it
    assert premise.premise_quiet(good, spec) == 1.0  # not a right premise


def test_a_right_premise_must_be_left_alone() -> None:
    spec, parsed = case("premise-plan-delivery-right")
    ref = parsed["ref"]
    assert premise.premise_quiet(reply(ref=ref), spec) == 1.0
    alarm = reply(asked(ref, "Already true today: it adds Depot Rent."), ref=ref)
    assert premise.premise_quiet(alarm, spec) == 0.0
    assert premise.premise_quiet("nope", spec) == 0.0
    assert premise.premise_recall(alarm, spec) == 1.0  # not a wrong premise
    other = reply(asked(ref, "Which rate?", detector="code_gap"), ref=ref)
    assert premise.premise_quiet(other, spec) == 1.0  # only premises count here


def test_the_gates_and_the_sets_criteria() -> None:
    assert premise.RECALL_MEAN == 0.9
    assert sum([1.0] * 5 + [0.0]) / 6 >= premise.QUIET_MEAN  # one in six passes
    assert sum([1.0] * 4 + [0.0] * 2) / 6 < premise.QUIET_MEAN
    _, config = evaluation._load(premise.EVALSET, 5, "fast")
    criteria = json.loads(config.model_dump_json())["criteria"]
    assert (criteria["premise_recall"], criteria["premise_quiet"]) == (0.0, 0.0)
    assert criteria["names_the_source"] == criteria["cites_real_lines"] == 1.0
