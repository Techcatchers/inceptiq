"""LOGIQ's Linker (ADR 0016 §1): one structured reply on ``fast``, no tools and no
sub-agents, in the Matcher's shape. It reads the request, the card and the owner's
replies, and one repo map per repo (built by code, ``core.knowledge.repo_map``), each
delimited as data, and names the areas of the change in business words with the map
entries that hold them, plus words to search with in the repo's own vocabulary.

Code checks the reply (``problem``, with the runtime's one retry): every ref is an entry
of a map that was sent, and no label or why writes a figure the request or the card
doesn't, and no label writes code. On the retry an unknown ref is waived (``last``) and
dropped (``split``), so no invented ref reaches a ranking. It never asks a question.
"""

import html
import itertools
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from core.agents import prompts
from core.agents.logiq.agent import VERSION, Reply, as_data, kept
from core.agents.logiq.agent import message as request_message
from core.agents.logiq.schemas import NUMBER, LinkerOutput
from core.agents.number_words import words
from core.agents.runtime.run import AgentSpec
from core.knowledge import model_map, repo_map
from core.knowledge.system_map import SystemKind, SystemMap

LINKER = AgentSpec(
    name="logiq_linker",
    version=VERSION,
    model="fast",
    output_schema=LinkerOutput,
)
_CODE_MARKS = ("_", "/", "#", "(")


def instruction() -> prompts.Prompt:
    return prompts.render(
        "logiq", "linker", schema=json.dumps(LinkerOutput.model_json_schema())
    )


ENTRY: dict[SystemKind, Callable[[SystemMap, str], str | None]] = {
    "code": repo_map.entry,
    "planning": model_map.entry,
}
"""The entry a ref names in a map of each kind, or None when it wasn't sent."""


def entry(found: SystemMap, ref: str) -> str | None:
    return ENTRY[found.kind](found, ref)


def _attrs(found: SystemMap) -> str:
    """A repo's tag as before (``repo``, ``commit``); a planning model's names its
    ``kind``, ``system`` and ``version`` (ADR 0016 §7 P1)."""
    pairs = (
        (("repo", found.label), ("commit", found.version))
        if found.kind == "code"
        else (("kind", "planning"), ("system", found.label), ("version", found.version))
    )
    return " ".join(
        f'{k}="{html.escape(v, quote=True)}"' for k, v in (*pairs, ("tier", found.tier))
    )


def message(
    request_text: str, card: str, replies: Sequence[Reply], maps: Sequence[SystemMap]
) -> str:
    """The request with the owner's replies (as the Clarifier reads them), the card,
    then each repo's map, every one delimited as data (PRD 14 §8)."""
    parts = [
        request_message(request_text, replies),
        f"<card>\n{as_data(card)}\n</card>",
    ]
    parts += [f"<map {_attrs(m)}>\n{as_data(m.text)}\n</map>" for m in maps]
    return "\n\n".join(parts)


def _camel(word: str) -> bool:
    return any(a.islower() and b.isupper() for a, b in itertools.pairwise(word))


def _figures(text: str) -> set[str]:
    """Its numbers and number words (rule 3: "three times" states a figure too)."""
    return set(NUMBER.findall(text)) | words(text)


def label_problem(label: str, stated: set[str]) -> str | None:
    """A label is the business's words: no code (``_``, ``/``, ``#``, ``(`` or a
    camelCase word) and no figure, in digits or words, the request or the card
    doesn't write."""
    if any(mark in label for mark in _CODE_MARKS) or any(map(_camel, label.split())):
        return f"write the label {label!r} in business words, with no code names"
    if made_up := _figures(label) - stated:
        return f"these numbers in {label!r} aren't in the request or the card: {sorted(made_up)}"
    return None


def _words(output: LinkerOutput, stated: set[str]) -> str | None:
    for area in output.areas:
        if (wrong := label_problem(area.label, stated)) is not None:
            return wrong
        if made_up := _figures(area.why) - stated:
            return f"these numbers aren't in the request or the card: {sorted(made_up)}"
    return None


def _known(ref: str, maps: Sequence[SystemMap]) -> bool:
    return any(entry(m, ref) is not None for m in maps)


def problem(
    output: LinkerOutput, maps: Sequence[SystemMap], stated: set[str]
) -> str | None:
    """What breaks the rules, or None: the words first, then every ref sent."""
    if (wrong := _words(output, stated)) is not None:
        return wrong
    unknown = [r for a in output.areas for r in a.refs if not _known(r, maps)]
    if unknown:
        return (
            f"these refs aren't entries of a map sent: {unknown[:5]}; copy each entry"
            " exactly as the map writes it, without its signature"
        )
    return None


def stated_numbers(request_text: str, card: str, replies: Sequence[Reply]) -> set[str]:
    said = " ".join([request_text, *(r.text for r in kept(replies)[0]), card])
    return _figures(said)


def checks(
    request_text: str, card: str, replies: Sequence[Reply], maps: Sequence[SystemMap]
) -> tuple[Callable[[LinkerOutput], str | None], Callable[[LinkerOutput], str | None]]:
    """``(check, last)`` for the runtime: the retry waives unknown refs, which
    ``split`` then drops; the words are never waived."""
    stated = stated_numbers(request_text, card, replies)
    return (
        lambda output: problem(output, maps, stated),
        lambda output: _words(output, stated),
    )


@dataclass(frozen=True)
class Area:
    n: int
    """The area's index in the Linker's reply."""
    label: str
    refs: list[str]
    """Entries of this system's map, normalised."""
    why: str


@dataclass
class Split:
    areas: dict[str, list[Area]] = field(default_factory=dict[str, list[Area]])
    """By system (its ``object``); a system with none is absent."""
    refs_dropped: int = 0
    areas_dropped: int = 0


def split(output: LinkerOutput, maps: Sequence[SystemMap]) -> Split:
    """Each area's refs, by the system whose map holds them (an area may span a repo
    and a model under one ``n``); an unknown ref is dropped
    and counted, and an area left with no ref is dropped and counted."""
    out = Split()
    for n, area in enumerate(output.areas):
        held: dict[str, list[str]] = {}
        for ref in area.refs:
            found = next(((m.object, e) for m in maps if (e := entry(m, ref))), None)
            if found is None:
                out.refs_dropped += 1
                continue
            held.setdefault(found[0], [])
            if found[1] not in held[found[0]]:
                held[found[0]].append(found[1])
        if not held:
            out.areas_dropped += 1
        for repo, refs in held.items():
            out.areas.setdefault(repo, []).append(Area(n, area.label, refs, area.why))
    return out
