"""The prompt facade (PRD 14 §3): versioned prompt files, rendered with typed variables.

A prompt lives at ``core/agents/<agent>/prompts/<name>.md`` and uses ``$name``
placeholders (``string.Template``), so JSON braces in a prompt are left alone. The hash
is of the file, not the rendering: one hash per prompt version, whatever the input.
"""

import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from string import Template

AGENTS = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Prompt:
    text: str
    prompt_hash: str


@cache
def _template(agent: str, name: str) -> tuple[Template, str]:
    path = AGENTS / agent / "prompts" / f"{name}.md"
    raw = path.read_text(encoding="utf-8")
    return Template(raw), hashlib.sha256(raw.encode()).hexdigest()[:16]


def render(agent: str, name: str, **values: str) -> Prompt:
    """The prompt with every placeholder filled.

    Raises:
        KeyError: a placeholder has no value. Nothing renders half-filled.
    """
    template, digest = _template(agent, name)
    return Prompt(text=template.substitute(values), prompt_hash=digest)
