"""LOGIQ's Matcher (ADR 0014 §2): one structured reply on ``fast``, no tools and no
sub-agents, in the Titler's shape. It reads an area of the business (a question's or a
risk floor's) and the project's department names, as data, and picks the most relevant
department, ``none`` or ``ambiguous``. Code checks the pick (``problem``) and the
runtime gives one retry; ``core/cr/areas.py`` runs it and caches the pick."""

import json
from collections.abc import Callable, Sequence

from core.agents import prompts
from core.agents.logiq.agent import VERSION
from core.agents.logiq.schemas import MatcherOutput
from core.agents.runtime.run import AgentSpec

MATCHER = AgentSpec(
    name="logiq_matcher",
    version=VERSION,
    model="fast",
    output_schema=MatcherOutput,
)
NONE = "none"
AMBIGUOUS = "ambiguous"


def instruction() -> prompts.Prompt:
    return prompts.render(
        "logiq", "matcher", schema=json.dumps(MatcherOutput.model_json_schema())
    )


def _data(text: str) -> str:
    """No ``<`` in an area or a name can open or close one of the message's blocks."""
    return text.replace("<", "&lt;")


def message(area: str, description: str, names: Sequence[str]) -> str:
    """The area, then the candidate names as a JSON list, each delimited as data (PRD
    14 §8)."""
    listed = json.dumps([_data(n) for n in names], ensure_ascii=False)
    return (
        f"<area>\n{_data(area)}: {_data(description)}\n</area>\n"
        f"<departments>\n{listed}\n</departments>"
    )


def verdict(pick: str, names: Sequence[str]) -> str | None:
    """The candidate ``pick`` names (in its own spelling), ``none``, ``ambiguous``, or
    ``None`` when it is none of them."""
    wanted = pick.strip().casefold()
    if wanted in (NONE, AMBIGUOUS):
        return wanted
    return next((n for n in names if n.casefold() == wanted), None)


def problem(pick: str, names: Sequence[str]) -> str | None:
    if verdict(pick, names) is None:
        return "pick exactly one name from <departments>, or none, or ambiguous"
    return None


def check(names: Sequence[str]) -> Callable[[MatcherOutput], str | None]:
    """``problem`` as the runtime's check."""
    return lambda output: problem(output.pick, names)
