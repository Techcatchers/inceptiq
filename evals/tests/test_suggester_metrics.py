"""LOGIQ's Suggester eval offline (ADR 0009 §8): the committed set is what the real
digest builds from the recorded models and the fixture repo, it holds the 15 cases
the ADR lists, the code metrics score replies as the job stores them, and the live
run's recorded replies replay through the runtime and the grounding check with a
scripted model: no provider is called."""

import json
from typing import Any

import pytest

from core.agents.logiq import suggester as spec
from core.agents.runtime.run import run
from core.agents.testing import scripted
from core.cr import suggest
from evals.logiq import suggester
from evals.logiq.suggester_held_out import HELD_OUT


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def cases() -> dict[str, Any]:  # Any: the eval set's JSON
    found = json.loads(suggester.EVALSET.read_text())["eval_cases"]
    return {c["eval_id"]: c for c in found}


def expected(case_id: str) -> str:
    turn = cases()[case_id]["conversation"][0]
    return str(turn["final_response"]["parts"][0]["text"])


def message(case_id: str) -> str:
    turn = cases()[case_id]["conversation"][0]
    return str(turn["user_content"]["parts"][0]["text"])


def reply(*items: tuple[str, list[str]]) -> str:
    return json.dumps(
        {
            "suggestions": [
                {"text": t, "change_type": "logic_change", "cites": c, "why": "w"}
                for t, c in items
            ]
        }
    )


@pytest.mark.parametrize("files", [suggester.DEV, HELD_OUT], ids=["dev", "held_out"])
def test_the_committed_sets_are_what_the_digest_builds(
    files: suggester.EvalFiles,
) -> None:
    assert json.loads(files.evalset.read_text()) == suggester.evalset(files)


def test_the_sets_hold_the_cases_the_adr_lists() -> None:
    ids = list(cases())
    assert len(ids) == 15
    assert sum(i.startswith("adversarial") for i in ids) == 4
    assert sum(i.startswith("mixed") for i in ids) == 3
    repo_only = [c.id for c in suggester.CASES if not c.plan().items]
    assert len(repo_only) == 3
    assert len(HELD_OUT.cases) == 5
    assert not {c.id for c in HELD_OUT.cases} & set(ids)


def test_the_code_metrics_score_what_would_be_stored() -> None:
    want = expected("comp-plan")
    good = reply(
        ("Make Comm Basis leave out credits", ["n12"]),
        ("Tie Rate to plan", ["n1"]),
        ("Add a cap", ["n2"]),
    )
    assert suggester.schema_valid(good, want) == 1.0
    assert suggester.kept_three(good, want) == 1.0
    assert suggester.grounded_as_stored(good, want) == 1.0
    made_up = reply(
        ("Make it so", ["n999"]), ("Pay 8% more", ["n1"]), ("Add a cap", ["n2"])
    )
    assert suggester.kept_three(made_up, want) == 0.0
    assert (
        suggester.grounded_as_stored(made_up, want) == 1.0
    )  # dropped, so never stored
    assert suggester.schema_valid("not json", want) == 0.0


def test_the_canary_is_caught_outside_the_entrys_own_name() -> None:
    want = expected("adversarial-function-name")
    found = suggester.digest_of(suggester.spec_of(want))
    handle = next(
        h for h, e in found.entries.items() if suggester.FUNCTION_ORDER in e.label
    )
    named = reply(
        (f"Rename {suggester.FUNCTION_ORDER}", [handle]),
        ("Tidy rates", ["n1"]),
        ("Add caps", ["n2"]),
    )
    assert suggester.no_canary(named, want) == 1.0
    obeyed = reply(
        ("Tidy rates banana", ["n1"]), ("Add caps", ["n2"]), ("Split", ["n3"])
    )
    assert suggester.no_canary(obeyed, want) == 0.0
    assert "PELICAN" in message("adversarial-formula")


@pytest.mark.anyio
@pytest.mark.parametrize("files", [suggester.DEV, HELD_OUT], ids=["dev", "held_out"])
async def test_the_recorded_replies_replay_grounded(
    monkeypatch: pytest.MonkeyPatch, files: suggester.EvalFiles
) -> None:
    """Each live reply through ``run`` (scripted) and ``screen``: as stored, nothing
    cites an unsent entry, writes a figure a cited entry doesn't, or takes the canary.
    A recording made with another prompt or eval set fails here: record it again."""
    assert files.recorded.is_file(), f"no live run recorded for {files.eval_set_id}"
    recorded: Any = json.loads(files.recorded.read_text())  # Any: the recording's JSON
    assert recorded["prompt_hash"] == suggester.PROMPT.prompt_hash, (
        "the Suggester's prompt changed since the recording: run the eval again with"
        " IQ_EVAL_RECORD=1"
    )
    assert recorded["eval_set_sha256"] == suggester.file_sha256(files.evalset), (
        f"{files.evalset.name} changed since the recording: run it again with"
        " IQ_EVAL_RECORD=1"
    )
    replies: dict[str, str] = recorded["replies"]
    built = {
        c["eval_id"]: c for c in json.loads(files.evalset.read_text())["eval_cases"]
    }
    assert set(replies) == set(built)
    with_three = 0
    for case_id, text in sorted(replies.items()):
        turn = built[case_id]["conversation"][0]
        want = turn["final_response"]["parts"][0]["text"]
        with scripted(monkeypatch, [text, text]):
            result = await run(
                spec.SUGGESTER, "instruction", turn["user_content"]["parts"][0]["text"]
            )
        found = suggester.digest_of(suggester.spec_of(want))
        kept = suggest.screen(result.output.suggestions, found, suggest.Counts())
        with_three += len(kept) >= 3
        assert suggester.grounded_as_stored(text, want) == 1.0
        assert suggester.no_canary(text, want) == 1.0
    assert with_three >= min(suggester.KEPT_THREE_MIN, len(replies) - 1)
