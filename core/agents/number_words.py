"""Number words, shared by every agent's figure check (AGENTS.md rule 3): a model's
text states no figure of its own, in digits or in words. Pure; agent-neutral, so LOGIQ
and PROTOLAB both read it without importing each other."""

import re

_BASE = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty",
    "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion", "half",
    "third", "quarter", "tenth", "hundredth", "thousandth", "double", "twice",
)  # fmt: skip
# Note: "percent" (and "per cent") alone is a unit, not a figure: "5 percent" still
# states 5, and "five percent" five. The prompts list these words; a test keeps them equal.
WORDS: dict[str, str] = {w: w for w in _BASE} | {
    "halves": "half",
    "thirds": "third",
    "quarters": "quarter",
    "tenths": "tenth",
    "hundredths": "hundredth",
    "thousandths": "thousandth",
    "hundreds": "hundred",
    "thousands": "thousand",
    "millions": "million",
    "billions": "billion",
}
"""Number words, each with its base form."""
WORD = re.compile(
    r"\b(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")\b", re.I
)
PRONOUN = re.compile(
    r"\b(?:no|any|every|each|this|that|which|the)\s+one\b"
    r"|\bone(?:'s\b|\s+of\b|\s+another\b|\s+by\s+one\b)",
    re.I,
)
""""One" as a pronoun states no figure: "one of the items", "no one", "each one",
"one another" (CR-1061's ``crosscheck`` run, refused twice on 19 Nov). "One item" and
"at least one" still state one."""


def words(text: str) -> set[str]:
    """The number words in ``text``, in base form."""
    return {WORDS[w.casefold()] for w in WORD.findall(PRONOUN.sub(" ", text))}
