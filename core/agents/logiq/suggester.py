"""LOGIQ's Suggester (ADR 0009 §3): one structured reply on ``everyday``, no tools and
no sub-agents. It reads a code-built digest of a project's graph and writes 3 to 5
example change requests, each citing the entries it would change. Code checks every
cite and number afterwards (``core/cr/suggest.py``); nothing here trusts the reply.
"""

import json
import re

from core.agents import prompts
from core.agents.logiq.agent import VERSION
from core.agents.logiq.schemas import SuggesterOutput
from core.agents.runtime.run import AgentSpec

SUGGESTER = AgentSpec(
    name="logiq_suggester",
    version=VERSION,
    model="everyday",
    output_schema=SuggesterOutput,
    max_output_tokens=4000,
)
_TAG = re.compile(r"<(/?)(graph)", re.IGNORECASE)


def instruction() -> prompts.Prompt:
    return prompts.render(
        "logiq", "suggester", schema=json.dumps(SuggesterOutput.model_json_schema())
    )


def message(digest: str) -> str:
    """The digest, delimited as data (PRD 14 §8): no tag in a name or formula can open
    or close ours."""
    return f"<graph>\n{_TAG.sub(r'&lt;\1\2', digest)}\n</graph>"
