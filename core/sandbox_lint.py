"""The sandbox's lint (ADR 0012 §3), from ``core.sandbox``: before code is sent, it refuses
imports outside the allow-list, reflection, frames, private attributes and numeric
literals other than 0, 1 and -1. **A lint for honest models, not a guarantee**: security
rests on the service. Pure; ``core.sandbox`` re-exports everything here."""

import ast
import re

# sandbox/child.py holds the same list (a test keeps them equal).
ALLOWED_IMPORTS = frozenset(
    {
        "collections",
        "dataclasses",
        "datetime",
        "decimal",
        "fractions",
        "functools",
        "itertools",
        "json",
        "math",
        "re",
        "statistics",
        "typing",
    }
)
FORBIDDEN_NAMES = frozenset(
    [
        "__import__",
        "breakpoint",
        "chr",
        "compile",
        "delattr",
        "eval",
        "exec",
        "getattr",
        "globals",
        "input",
        "locals",
        "open",
        "ord",
        "setattr",
        "vars",
    ]
)
# Frames, code and tracebacks, and the modules an allowed module holds (``dataclasses.sys``,
# ``typing.operator``). Any name starting with ``_`` is refused as well.
FORBIDDEN_ATTRS = frozenset(
    [
        "ag_code",
        "ag_frame",
        "builtins",
        "co_code",
        "cr_code",
        "cr_frame",
        "f_back",
        "f_builtins",
        "f_code",
        "f_globals",
        "f_locals",
        "gi_code",
        "gi_frame",
        "inspect",
        "modules",
        "operator",
        "os",
        "posix",
        "sys",
        "tb_frame",
        "tb_next",
        "types",
    ]
)
# Converters that turn a string into a number: Decimal("0.08") hides a literal.
NUMBER_CALLS = frozenset({"Decimal", "Fraction", "complex", "float", "int"})
ALLOWED_NUMBERS = (0, 1)  # and -1, which parses as -(1)
ALLOWED_NUMBER_TEXT = frozenset({"0", "1", "-1"})
# "0.08" or "8%" in a string is a literal too: Decimal("0.08") would slip past otherwise.
NUMBER_TEXT = re.compile(
    r"[-+]?(0[xob][\da-f_]+|(\d[\d_]*(\.\d*)?|\.\d+)([eE][-+]?\d+)?%?)", re.IGNORECASE
)
MAX_CODE = 100_000  # the service's own cap


def _dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _bad_attr(name: str) -> bool:
    return name.startswith("_") or name in FORBIDDEN_ATTRS


def _constant_operation(node: ast.BinOp | ast.UnaryOp) -> str | None:
    """``1 + 1`` or ``True + True`` builds a literal from allowed ones; ``-1`` is fine."""
    if isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.USub) and _is_one(node.operand):
            return None
        operands = [node.operand]
    else:
        operands = [node.left, node.right]
    if all(isinstance(o, ast.Constant) for o in operands):
        return "an operation on constants: make the result a parameter"
    return None


def _is_one(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and type(node.value) in (int, float)
        and node.value == 1
    )


def _number_call(node: ast.Call) -> str | None:
    func = node.func
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
    texts = [
        a for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)
    ]
    if name in NUMBER_CALLS and texts:
        return f"{name}() on a string: make the number a parameter"
    return None


def _import_problem(node: ast.Import | ast.ImportFrom) -> str | None:
    if isinstance(node, ast.ImportFrom):
        if node.level:
            return "relative imports are not allowed"
        names = [node.module or ""]
    else:
        names = [alias.name for alias in node.names]
    bad = [n for n in names if n.partition(".")[0] not in ALLOWED_IMPORTS]
    return f"import of {', '.join(bad)} is not allowed" if bad else None


def _constant_problem(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, int | float | complex | str):
        return None
    if isinstance(value, str):
        text = value.strip()
        if NUMBER_TEXT.fullmatch(text) and text not in ALLOWED_NUMBER_TEXT:
            return f"number {value!r} in a string: make it a parameter"
        return None
    if isinstance(value, complex) or value not in ALLOWED_NUMBERS:
        return f"numeric literal {value!r}: make it a parameter"
    return None


def _access_problem(node: ast.AST) -> str | None:
    match node:
        case ast.Name(id=name) if name in FORBIDDEN_NAMES or _dunder(name):
            return f"{name} is not allowed"
        case ast.Attribute(attr=attr) if _bad_attr(attr):
            return f"attribute {attr} is not allowed"
        case ast.MatchClass(kwd_attrs=attrs):  # case C(__class__=x) reads attributes
            bad = [a for a in attrs if _bad_attr(a)]
            return f"attribute {', '.join(bad)} is not allowed" if bad else None
        case _:
            return None


def _node_problem(node: ast.AST) -> str | None:
    match node:
        case ast.Import() | ast.ImportFrom():
            return _import_problem(node)
        case ast.Constant(value=value):
            return _constant_problem(value)
        case ast.BinOp() | ast.UnaryOp():
            return _constant_operation(node)
        case ast.Call():
            return _number_call(node)
        case _:
            return _access_problem(node)


def _format_specs(tree: ast.AST) -> set[int]:
    """The literal text of f-string format specs: ``{x:10}`` is layout, not a figure.
    Only that text: an expression nested in a spec is checked like any other."""
    return {
        id(part)
        for node in ast.walk(tree)
        if isinstance(node, ast.FormattedValue)
        and isinstance(node.format_spec, ast.JoinedStr)
        for part in node.format_spec.values
        if isinstance(part, ast.Constant) and isinstance(part.value, str)
    }


def check(code: str, entry: str) -> list[str]:
    """Why the sandbox mustn't be sent ``code``, one line each; empty when it may.

    ``entry`` must be a public function defined at the top level, called as
    ``entry(record, params)`` and returning ``{outputs, trace}``.
    """
    if not entry.isidentifier() or entry.startswith("_"):
        return [f"entry {entry!r} must be a public function name"]
    if len(code) > MAX_CODE:
        return [f"the code is over {MAX_CODE} characters"]
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return [f"the code doesn't parse: {type(exc).__name__}"]
    skip = _format_specs(tree)
    problems = [
        f"line {getattr(node, 'lineno', 0)}: {text}"
        for node in ast.walk(tree)
        if id(node) not in skip and (text := _node_problem(node)) is not None
    ]
    if not any(
        isinstance(node, ast.FunctionDef) and node.name == entry for node in tree.body
    ):
        problems.append(f"define {entry}(record, params) at the top level")
    return problems
