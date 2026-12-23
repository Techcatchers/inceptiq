"""The Explorer's three outcome-phrased cases (ADR 0016 §6): two on PyLyrics, one on the
commission fixture, each read from the slices the Linker's picks give through the real
fusion and cap. Built at run time under ``/tmp`` (PyLyrics' code is never committed),
with the Explorer's five metrics; whether the ``likely`` notes land on the gold
functions is reported (``likely_on_gold``), not gated."""

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from core.agents.logiq import agent
from core.agents.runtime.evaluation import metric_against
from core.cr import explore_read
from core.cr.snapshot import System
from core.knowledge.impact import LinkArea, RepoLink, what_it_touches
from evals.code_link import repos
from evals.code_link.cases import EXTRACT, GET, SEARCH
from evals.code_link.run import CARD
from evals.logiq import explorer

EVALSET = repos.WORK / "explorer_outcome.evalset.json"
CREDITS = "commission/credits.py#net_of_customer_credits"


@dataclass(frozen=True)
class Case:
    id: str
    repo: str
    request: str
    link: RepoLink
    """The Linker's picks for the request: its areas and kept terms."""
    gold: tuple[str, ...]


CASES = (
    Case(
        "outcome-cr1060",
        "pylyrics",
        "I want to integrate LLM and change the traditional retrieval way for this lib,"
        " how much of a change is this in this repo?",
        RepoLink(
            areas=[LinkArea(n=0, functions=[GET, SEARCH, EXTRACT])],
            terms=["search", "request", "extract", "lyrics"],
        ),
        (GET, SEARCH),
    ),
    Case(
        "outcome-misspelt",
        "pylyrics",
        "Make it find lyrics even when the song name is misspelt.",
        RepoLink(
            areas=[LinkArea(n=0, functions=[GET, SEARCH])],
            terms=["spelling", "corrected", "query", "search"],
        ),
        (GET,),
    ),
    Case(
        "outcome-money-back",
        "commission",
        "Reps shouldn't be paid on money we give back to customers.",
        RepoLink(
            areas=[LinkArea(n=0, functions=[CREDITS])],
            terms=["credits", "credit", "applied"],
        ),
        (CREDITS,),
    ),
)


async def _none(_refs: object) -> list[object]:
    return []


async def _case(case: Case) -> dict[str, object]:
    indexed = repos.pylyrics() if case.repo == "pylyrics" else repos.commission()
    found = await what_it_touches(
        indexed.text_db,
        case.request,
        _none,  # pyright: ignore[reportArgumentType]
        repo=indexed.object,
        commit=indexed.commit,
        link=case.link,
    )
    system = System(
        connection_id=uuid.UUID(int=0),
        system="fixture",
        object=indexed.object,
        state="done",
        commit=indexed.commit,
        error=None,
    )
    pieces, _ = explore_read.slices([(system, found)])
    message = agent.explorer_message(case.request, CARD, pieces)
    spec = {
        "planted": [],
        "quiet": True,
        "slices": {p.ref: [p.start_line, p.end_line] for p in pieces},
        "numbers": sorted(explorer.stated(case.request, CARD, pieces)),
        "gold": [f"{indexed.object}:{g}" for g in case.gold],
    }
    turn = {
        "invocation_id": f"{case.id}-1",
        "user_content": {"role": "user", "parts": [{"text": message}]},
        "final_response": {"role": "model", "parts": [{"text": json.dumps(spec)}]},
    }
    return {
        "eval_id": case.id,
        "conversation": [turn],
        "session_input": {
            "app_name": "logiq_explorer",
            "user_id": "eval-user",
            "state": {},
        },
    }


async def evalset() -> Path:
    """Write the set and its criteria (the Explorer's, plus the reported metric)."""
    body = {
        "eval_set_id": "logiq_explorer_outcome",
        "name": "LOGIQ Explorer, outcome words (ADR 0016)",
        "eval_cases": [await _case(c) for c in CASES],
    }
    EVALSET.parent.mkdir(parents=True, exist_ok=True)
    EVALSET.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")
    config = json.loads((explorer.HERE / "explorer.test_config.json").read_text())
    config["criteria"]["likely_on_gold"] = 0.0
    config["custom_metrics"]["likely_on_gold"] = {
        "code_config": {"name": "evals.code_link.explorer_cases.likely_on_gold_metric"}
    }
    config_file = EVALSET.with_name("explorer_outcome.test_config.json")
    config_file.write_text(json.dumps(config, indent=2) + "\n")
    return EVALSET


def likely_on_gold(reply: str, expected: str) -> float:
    """The share of the gold functions LOGIQ noted ``likely``: reported, not gated."""
    output = explorer._parse(reply)
    gold = json.loads(expected or "{}").get("gold") or []
    if output is None or not gold:
        return 0.0
    likely = {n.ref for n in output.notes if n.changes == "likely"}
    return len(likely & set(gold)) / len(gold)


likely_on_gold_metric = metric_against(likely_on_gold)
