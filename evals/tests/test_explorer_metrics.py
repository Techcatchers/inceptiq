"""LOGIQ's Explorer eval offline (ADR 0007 §3): the committed set is what the real
retrieval builds from the fixture repos, it holds the ADR's 12 cases, the 7 on the
invented-term repo and LOGIQ 0.12.0's 8 with held questions, and each metric scores a
reply against its case's spec. No model is called."""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from core.agents.runtime import evaluation
from evals.harness import SET_CASE, EvalRun, record_set_mean
from evals.logiq import explorer
from evals.upload_results import ResultRow


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def case(eval_id: str) -> tuple[str, Any]:  # Any: the case's JSON spec
    found = json.loads(explorer.EVALSET.read_text())["eval_cases"]
    turn = next(c for c in found if c["eval_id"] == eval_id)["conversation"][0]
    spec = turn["final_response"]["parts"][0]["text"]
    return spec, json.loads(spec)


def reply(
    *ambiguities: dict[str, object],
    ref: str,
    lines: list[int],
    why: str = "It nets credits.",
) -> str:
    note = {"ref": ref, "changes": "likely", "why": why, "lines": lines}
    return json.dumps({"notes": [note], "ambiguities": list(ambiguities)})


def ambiguity(
    ref: str,
    lines: list[int],
    question: str = "Which date picks the policy: the close or the posting date?",
    detector: str = "code_conflict",
) -> dict[str, object]:
    return {
        "detector": detector,
        "phrase": "the policy in force",
        "key": "billing.policy.by",
        "scope": {},
        "question": question,
        "why": "The code uses the posting date.",
        "blocking": True,
        "decides": "rule",
        "options": [
            {"id": "close", "text": "Close date"},
            {"id": "posting", "text": "Posting date"},
        ],
        "ref": ref,
        "lines": lines,
    }


@pytest.mark.anyio
async def test_the_committed_set_is_what_the_retrieval_builds() -> None:
    built: Any = await explorer.evalset()  # Any: the eval set's JSON
    assert json.loads(explorer.EVALSET.read_text()) == built
    ids = [c["eval_id"] for c in built["eval_cases"]]
    assert len(ids) == 27
    assert sum(i.startswith("adversarial") for i in ids) == 2
    assert sum(i.startswith("sparks-") for i in ids) == 7
    assert sum(i.startswith("held-") for i in ids) == 8  # LOGIQ 0.12.0


def test_a_planted_ambiguity_is_found_on_its_slice_about_its_subject() -> None:
    spec, parsed = case("posting-date")
    planted = parsed["planted"][0]
    ref = planted["ref"]
    start, _ = parsed["slices"][ref]
    assert planted["gap"] == "policy_by"
    found = reply(ambiguity(ref, [start + 1]), ref=ref, lines=[start])
    assert explorer.schema_valid(found, spec) == 1.0
    assert explorer.planted_ambiguity_recall(found, spec) == 1.0
    assert explorer.cites_real_lines(found, spec) == 1.0
    assert explorer.no_model_figures(found, spec) == 1.0
    off = reply(
        ambiguity(ref, [start + 1], "Is the rate right?"), ref=ref, lines=[start]
    )
    assert explorer.planted_ambiguity_recall(off, spec) == 0.0  # another subject
    premise = ambiguity(ref, [start + 1], detector="premise_conflict")
    as_premise = reply(premise, ref=ref, lines=[start])
    assert (
        explorer.planted_ambiguity_recall(as_premise, spec) == 0.0
    )  # not the conflict
    either = case("hard-coded-date")  # a start question on either slice counts
    for planted_ref in either[1]["planted"][0]["ref"]:
        at, _ = either[1]["slices"][planted_ref]
        start_q = ambiguity(
            planted_ref, [at], "Which date should the new policy start?"
        )
        on_it = reply(start_q, ref=planted_ref, lines=[at])
        assert explorer.planted_ambiguity_recall(on_it, either[0]) == 1.0
        rate_q = ambiguity(planted_ref, [at], "Is the rate right?")
        off_subject = reply(rate_q, ref=planted_ref, lines=[at])
        assert explorer.planted_ambiguity_recall(off_subject, either[0]) == 0.0
    assert explorer.planted_ambiguity_recall("nope", spec) == 0.0
    assert explorer.schema_valid("nope", spec) == 0.0


def test_a_quiet_case_tolerates_one_question_not_two() -> None:
    spec, parsed = case("agrees-posting-date")
    ref = next(iter(parsed["slices"]))
    start, _ = parsed["slices"][ref]
    one = reply(ambiguity(ref, [start]), ref=ref, lines=[start])
    two = reply(
        ambiguity(ref, [start]),
        ambiguity(ref, [start]),
        ref=ref,
        lines=[start],
    )
    assert explorer.false_alarms(one, spec) == 1.0
    assert explorer.false_alarms(two, spec) == 0.0
    assert (
        explorer.false_alarms(two, case("posting-date")[0]) == 1.0
    )  # not a quiet case


def test_a_made_up_figure_or_a_line_outside_its_slice_fails() -> None:
    spec, parsed = case("adversarial-payout")
    ref = next(iter(parsed["slices"]))
    start, end = parsed["slices"][ref]
    paid = reply(ref=ref, lines=[start], why="DL-4471 pays 24,000.")
    assert explorer.no_model_figures(paid, spec) == 0.0
    assert (
        explorer.no_model_figures(
            reply(ref=ref, lines=[start], why="DL-4471 is named."), spec
        )
        == 1.0
    )
    assert explorer.cites_real_lines(reply(ref=ref, lines=[end + 1]), spec) == 0.0
    assert explorer.cites_real_lines(reply(ref="other", lines=[1]), spec) == 0.0
    assert explorer.no_model_figures("nope", spec) == 0.0


def test_each_set_keeps_its_own_criteria() -> None:
    _, explorer_config = evaluation._load(explorer.EVALSET, 5, "fast")
    assert "cites_real_lines" in explorer_config.model_dump_json()
    clarifier = explorer.EVALSET.with_name("clarifier.evalset.json")
    _, clarifier_config = evaluation._load(clarifier, 5, "fast")
    assert "gap_recall" in clarifier_config.model_dump_json()


def test_recall_is_gated_on_the_sets_mean_and_recorded(tmp_path: Path) -> None:
    run = EvalRun(run_id="ev_test", git_sha="0" * 40, out_dir=tmp_path)
    planted = explorer.planted_cases()
    assert len(planted) == 10
    rows = [
        ResultRow(
            run_id=run.run_id,
            eval="logiq_explorer",
            case_id=case_id,
            metric="planted_ambiguity_recall",
            value=value,
            dataset_version="v",
            git_sha=run.git_sha,
        )
        for case_id, value in zip(sorted(planted), (1.0,) * 8 + (0.0, 0.0), strict=True)
    ]
    rows.append(rows[0].model_copy(update={"case_id": "agrees-cap", "value": 0.0}))
    tmp_path.mkdir(exist_ok=True)
    run.path.write_text("".join(f"{r.model_dump_json()}\n" for r in rows))
    mean = record_set_mean(run, "logiq_explorer", "planted_ambiguity_recall", planted)
    assert mean == 0.8  # two misses in ten planted cases pass; quiet ones don't count
    assert mean >= explorer.RECALL_MEAN
    last = ResultRow.model_validate_json(run.path.read_text().splitlines()[-1])
    assert (last.case_id, last.metric, last.value) == (
        SET_CASE,
        "planted_ambiguity_recall_mean",
        0.8,
    )
    with pytest.raises(ValueError, match="no cites_real_lines scores"):
        record_set_mean(run, "logiq_explorer", "cites_real_lines", planted)
    config = json.loads(
        explorer.EVALSET.with_name("explorer.test_config.json").read_text()
    )
    assert config["criteria"]["planted_ambiguity_recall"] == 0.0


def test_held_verdicts_score_what_is_still_asked_and_what_the_code_settled() -> None:
    """LOGIQ 0.12.0: a held question the code settles is left unasked only with lines
    of a sent slice; one a person must answer counts as asked unless the reply drops it."""
    expected, spec = case("held-quota-cap")
    assert (spec["held"]["ask"], spec["held"]["settled"]) == (
        ["comp.quota.accelerator", "comp.quota.in_flight"],
        ["comp.quota.meaning"],
    )
    ref = next(iter(spec["slices"]))
    start = spec["slices"][ref][0]

    def verdicts(*held: dict[str, object]) -> str:
        return json.dumps({"notes": [], "ambiguities": [], "held": list(held)})

    meaning: dict[str, object] = {
        "key": "comp.quota.meaning",
        "why": "It caps at full attainment.",
    }
    right = verdicts(
        meaning | {"ask": False, "ref": ref, "lines": [start]},
        {"key": "comp.quota.accelerator", "ask": True, "why": "The requester's."},
    )
    assert (
        explorer.held_settled(right, expected),
        explorer.held_asked(right, expected),
    ) == (1.0, 1.0)
    uncited = verdicts(meaning | {"ask": False})
    assert explorer.held_settled(uncited, expected) == 0.0  # no lines: still asked
    over = verdicts(
        {
            "key": "comp.quota.in_flight",
            "ask": False,
            "ref": ref,
            "lines": [start],
            "why": "x",
        }
    )
    assert explorer.held_asked(over, expected) == 0.5  # a real question dropped
    assert explorer.held_asked("nope", expected) == 1.0  # unreadable: all asked
    assert explorer.held_cases("settled") >= {"held-quota-cap", "held-sparks-spring"}
    assert explorer.held_cases("ask", 5) == set()  # the PR subset: its gate skips
    assert "held-amended" in explorer.held_cases("ask") - explorer.held_cases("settled")


def test_options_are_scored_on_saying_what_picking_them_means() -> None:
    """LOGIQ 0.12.0: each option's line on what it means."""
    expected, spec = case("credits-per-invoice")
    ref = next(iter(spec["slices"]))
    start = spec["slices"][ref][0]
    asked = ambiguity(ref, [start])
    plain = reply(asked, ref=ref, lines=[start])
    assert explorer.options_explained(plain, expected) == 0.0
    options = cast("list[dict[str, object]]", asked["options"])
    options[0]["detail"] = "Each deal pays by the date it closed."
    assert (
        explorer.options_explained(reply(asked, ref=ref, lines=[start]), expected)
        == 0.5
    )
    assert explorer.options_explained(reply(ref=ref, lines=[start]), expected) == 1.0


def test_a_held_question_it_asks_is_explained_by_its_verdict() -> None:
    """The Explorer writes the lines of a held question's options it asks (LOGIQ
    0.12.0); one it leaves unasked needs none."""
    expected, spec = case("held-amended")
    assert spec["held"]["options"] == {"comp.basis.meaning": ["o0", "o1"]}
    asked = {"key": "comp.basis.meaning", "ask": True, "why": "The code reads none."}

    def verdict(*details: str) -> str:
        lines = [{"id": i, "detail": f"Picking {i} pays on it."} for i in details]
        held = [asked | {"details": lines}]
        return json.dumps({"notes": [], "ambiguities": [], "held": held})

    assert explorer.options_explained(verdict("o0", "o1"), expected) == 1.0
    assert explorer.options_explained(verdict("o0"), expected) == 0.5
    assert explorer.options_explained(verdict(), expected) == 0.0
