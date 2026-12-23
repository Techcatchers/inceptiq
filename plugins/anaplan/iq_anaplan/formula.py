"""What an Anaplan formula names (ADR 0006 §4): one ``re`` scan, then names resolved
against the same export's catalogue, longest match first, since unquoted names contain
spaces. Dependencies, not behaviour: both branches of an ``IF`` count, and nothing is
evaluated. Pure. Errors never quote the formula: it is free text a modeller wrote.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from inceptiq_sdk.planning import Role

ROLES: dict[str, Role] = {
    "LOOKUP": "lookup",
    "SELECT": "select",
    "SUM": "aggregate",
    "AVERAGE": "aggregate",
    "MIN": "aggregate",
    "MAX": "aggregate",
    "ANY": "aggregate",
    "ALL": "aggregate",
    "FIRSTNONBLANK": "aggregate",
    "LASTNONBLANK": "aggregate",
    "TEXTLIST": "aggregate",
}
"""The mapping keywords (``[KEYWORD: …]``) and the role each gives what follows."""
BUILT_IN = frozenset({"Time", "Versions"})
"""Built-in dimensions: ``Time.…`` and ``Versions.…`` give no edge."""
_WORD = r"""[^\s.,'"\[\]()+\-*/=<>:&^]"""
_TOKEN = re.compile(
    rf"""
      (?P<text>"[^"]*")
    | '(?P<quoted>[^']*)'
    | (?P<kw>(?:{"|".join(ROLES)})\s*:)
    | (?P<num>\d+(?:\.\d+)?(?!{_WORD}))
    | (?P<word>{_WORD}+)
    | (?P<dot>\.)
    | (?P<open>[\[(])
    | (?P<close>[\])])
    | (?P<comma>,)
    | (?P<space>\s+)
    | (?P<other>[-+*/=<>&^:]+)
    | (?P<bad>.)
    """,
    re.VERBOSE | re.DOTALL,
)
_ATOMS = frozenset({"word", "quoted"})
KEYWORDS = frozenset({"IF", "THEN", "ELSE", "AND", "OR", "NOT"})
"""Where a built-in qualifier's unquoted name stops (``Time.All Periods THEN …``)."""
type Token = tuple[str, str]


class UnscannableError(ValueError):
    """The formula doesn't scan: an open quote or unbalanced brackets."""


def _norm(name: str) -> str:
    return " ".join(name.split())


@dataclass(frozen=True)
class Catalogue:
    """Every name in one export. Built with ``build``, which normalises spaces."""

    line_items: Mapping[str, Mapping[str, str]]
    """Module name -> line item name -> ID."""
    lists: Mapping[str, str]
    """List name -> ID."""
    properties: Mapping[str, frozenset[str]]
    """List name -> its property names."""
    max_words: int = 1
    """The longest name, in words: no name match looks further than this."""

    @classmethod
    def build(
        cls,
        line_items: Iterable[tuple[str, str, str]],
        lists: Iterable[tuple[str, str, Iterable[str]]],
    ) -> Catalogue:
        """From ``(module, name, id)`` and ``(name, id, property names)`` rows."""
        modules: dict[str, dict[str, str]] = {}
        for module, name, id_ in line_items:
            modules.setdefault(_norm(module), {})[_norm(name)] = id_
        lists = list(lists)
        properties = {
            _norm(name): frozenset(_norm(p) for p in props) for name, _, props in lists
        }
        names = [
            *modules,
            *(name for items in modules.values() for name in items),
            *properties,
            *(p for props in properties.values() for p in props),
        ]
        return cls(
            line_items=modules,
            lists={_norm(name): id_ for name, id_, _ in lists},
            properties=properties,
            max_words=max((len(n.split()) for n in names), default=1),
        )


@dataclass(frozen=True)
class Ref:
    kind: Literal["line_item", "list"]
    id: str
    role: Role
    property: str | None = None
    item: str | None = None
    exact: bool = True
    """``False``: a bare name that is both a local line item and a list."""


def scan(formula: str) -> list[Token]:
    """``(kind, text)`` pairs; spaces dropped, a text literal kept as a separator.

    Raises:
        UnscannableError: An open quote.
    """
    tokens: list[Token] = []
    for match in _TOKEN.finditer(formula):
        kind = match.lastgroup or "bad"
        if kind == "bad":
            msg = "a formula has an open quote"
            raise UnscannableError(msg)
        if kind != "space":
            tokens.append((kind, match.group(kind)))
    return tokens


def _run_end(tokens: list[Token], i: int, limit: int) -> int:
    """Where the atom at ``i`` ends, at most ``limit`` tokens on: one quoted name, or a
    word and the words and numbers after it (``Top 10 Deals``)."""
    if tokens[i][0] == "quoted":
        return i + 1
    end, stop = i + 1, min(len(tokens), i + limit)
    while end < stop and tokens[end][0] in {"word", "num"}:
        end += 1
    return end


def _longest(
    tokens: list[Token], i: int, names: Mapping[str, object], limit: int
) -> tuple[str, int] | None:
    """The longest name in ``names`` starting at ``i``, and the index after it."""
    if i >= len(tokens) or tokens[i][0] not in _ATOMS:
        return None
    end = _run_end(tokens, i, limit)
    for stop in range(end, i, -1):
        name = _norm(" ".join(text for _, text in tokens[i:stop]))
        if name in names:
            return name, stop
    return None


class _Resolver:
    def __init__(self, tokens: list[Token], module: str, names: Catalogue) -> None:
        self.tokens, self.names = tokens, names
        self.local = names.line_items.get(_norm(module), {})
        self.known = {*BUILT_IN, *names.line_items, *names.lists}
        self.limit = names.max_words
        self.refs: list[Ref] = []
        self.unresolved = 0

    def _builtin(self, after: int) -> int:
        """Skip ``Time.…`` or ``Versions.…``'s name: a quoted one, or words up to an
        ``IF``/``THEN``/``ELSE``/``AND``/``OR``/``NOT``."""
        tokens = self.tokens
        if after < len(tokens) and tokens[after][0] == "quoted":
            return after + 1
        end = after
        while end < len(tokens) and tokens[end][0] in {"word", "num"}:
            if tokens[end][1] in KEYWORDS:
                break
            end += 1
        return max(end, after + 1)

    def qualified(self, i: int, qualifier: str, role: Role) -> int:
        """``qualifier.<name>`` at ``i`` (the dot); returns the index after it."""
        names, after, limit = self.names, i + 1, self.limit
        if qualifier in BUILT_IN:
            return self._builtin(after)
        if qualifier in names.line_items:
            items = names.line_items[qualifier]
            if found := _longest(self.tokens, after, items, limit):
                self.refs.append(Ref("line_item", items[found[0]], role))
                return found[1]
        if qualifier in names.lists:  # also a module's name: not a line item of it
            list_id = names.lists[qualifier]
            props = dict.fromkeys(names.properties[qualifier])
            if found := _longest(self.tokens, after, props, limit):
                self.refs.append(Ref("list", list_id, role, property=found[0]))
                return found[1]
            if after < len(self.tokens) and self.tokens[after][0] in _ATOMS:
                # Note: an unquoted item is one word; Anaplan quotes the rest (P9).
                item = _norm(self.tokens[after][1])
                self.refs.append(Ref("list", list_id, role, item=item))
                return after + 1
        self.unresolved += 1
        return after + 1

    def bare(self, i: int, role: Role) -> int:
        """A bare name at ``i``: a line item of the formula's module, or a list."""
        local = _longest(self.tokens, i, self.local, self.limit)
        listed = _longest(self.tokens, i, self.names.lists, self.limit)
        if local and (not listed or local[1] >= listed[1]):
            name, stop = local
            exact = not listed or listed[1] < stop
            self.refs.append(Ref("line_item", self.local[name], role, exact=exact))
            return stop
        if listed:
            self.refs.append(Ref("list", self.names.lists[listed[0]], role))
            return listed[1]
        if self.tokens[i][0] == "quoted":  # a quoted name is a name: count the miss
            self.unresolved += 1
        return i + 1  # a function, keyword or unknown word: no edge

    def atom(self, i: int, role: Role) -> int:
        tokens = self.tokens
        end = _run_end(tokens, i, self.limit)
        if end < len(tokens) and tokens[end][0] == "dot":
            qualifier = _norm(" ".join(text for _, text in tokens[i:end]))
            if qualifier in self.known or end - i == 1:
                return self.qualified(end, qualifier, role)
        return self.bare(i, role)


def references(formula: str, *, module: str, names: Catalogue) -> tuple[list[Ref], int]:
    """The line items and lists ``formula`` (in ``module``) names, in order and with
    repeats, and how many ``X.Y`` pairs resolved to nothing.

    Raises:
        UnscannableError: An open quote, or unbalanced brackets.
    """
    tokens = scan(formula)
    resolver = _Resolver(tokens, module, names)
    stack: list[tuple[str, Role]] = []
    i = 0
    while i < len(tokens):
        kind, text = tokens[i]
        role: Role = stack[-1][1] if stack else "operand"
        if kind in _ATOMS:
            i = resolver.atom(i, role)
            continue
        if kind == "open":
            stack.append((text, "operand" if text == "[" else role))
        elif kind == "close":
            if not stack or stack.pop()[0] != {"]": "[", ")": "("}[text]:
                msg = "a formula's brackets don't balance"
                raise UnscannableError(msg)
        elif kind == "kw" and stack:
            stack[-1] = (stack[-1][0], ROLES[text[:-1].strip()])
        elif kind == "comma" and stack and stack[-1][0] == "[":
            stack[-1] = ("[", "operand")
        i += 1
    if stack:
        msg = "a formula's brackets don't balance"
        raise UnscannableError(msg)
    return resolver.refs, resolver.unresolved
