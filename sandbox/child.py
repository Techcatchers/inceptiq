"""One sandbox run (ADR 0012 §2). ``server.py`` starts it as ``python -I -S child.py``
with an empty env, a fresh working directory under /tmp and a 5 s wall clock. It reads
``{code, entry, calls}`` as JSON on stdin and writes ``{"results": [...]}`` on stdout.

Order matters, and every step before the audit hook runs only this file's code:
1. the rlimits (CPU 2 s, address space 256 MB, file size 1 MB, no core dump, no new
   process), lowered for good: a process without capabilities can't raise them again;
2. stdin, then every module the code may use, imported now;
3. the audit hook. From here on any new import is refused, and so is every audit event
   not on ``ALLOWED_EVENTS``: sockets, subprocesses, ``ctypes``, frames, ``open``
   outside the run's own directory. It fails closed: an event nobody listed is refused.

The hook is a layer, not the boundary. The container is: no network out, a read-only
root, no secrets, no capabilities, a non-root user.
"""

import sys

# The allow-list (ADR 0012 §2). core/sandbox.py's AST check holds the same list; a test
# keeps the two equal.
ALLOWED_MODULES = frozenset(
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
# What ``datetime``'s C code imports by itself on first use: ``strptime`` needs the first,
# ``strftime`` and ``date.today`` the second. Never handed to the code (``importer``).
_DATE_HELPERS = frozenset({"_strptime", "time"})
# Submodules the allowed ones import lazily on first use, loaded before the hook.
_PRELOAD = (*sorted(ALLOWED_MODULES), "collections.abc", *sorted(_DATE_HELPERS))
# The events plain computation raises on 3.14 (probed): dataclasses and NamedTuple compile
# and exec their methods and build functions, classes set their attributes, namedtuple asks
# its caller's module name, ``id`` is audited.
ALLOWED_EVENTS = frozenset(
    {
        "builtins.id",
        "compile",
        "exec",
        "function.__new__",
        "object.__setattr__",
        "sys._getframemodulename",
    }
)
# The audited attribute reads dataclasses and NamedTuple need. ``gi_frame``, ``tb_frame``
# and the other frame reads stay refused, and so does making code (``code.__new__``).
ALLOWED_GETATTR = frozenset({"__code__", "__defaults__", "__kwdefaults__"})
# Reflection, I/O and code loading, gone from the code's builtins. ``__import__`` is
# replaced by an importer that only hands out the allow-list.
REMOVED_BUILTINS = (
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "getattr",
    "globals",
    "input",
    "locals",
    "open",
    "setattr",
    "vars",
)
SECOND = 1
MB = 1024 * 1024
LIMITS = {  # resource name: (soft, hard)
    "RLIMIT_CPU": (2 * SECOND, 3 * SECOND),  # SIGXCPU at 2 s, SIGKILL at 3 s
    "RLIMIT_AS": (256 * MB, 256 * MB),
    "RLIMIT_FSIZE": (MB, MB),
    "RLIMIT_CORE": (0, 0),
    "RLIMIT_NPROC": (0, 0),  # no fork, no thread: a second line behind the hook
}
ERROR_CHARS = 300


def _set_limits() -> None:
    import resource  # noqa: PLC0415 - only the child sets limits

    for name, limits in LIMITS.items():
        resource.setrlimit(getattr(resource, name), limits)


def _install_hook() -> None:
    """Refuse every audit event but the listed ones, and ``open`` of an absolute path
    inside this run's own working directory.

    Everything the hook touches is bound here, in its closure, builtins included: the
    code can reach this module's globals (``sys.modules['__main__']``) and shadow
    ``type`` or ``str`` there, but not a closure cell.
    """
    import posix  # noqa: PLC0415 - loaded at startup; its normpath is C, not patchable

    _type, _str, _bytes, _refused = type, str, bytes, PermissionError
    allowed, getattr_ok = ALLOWED_EVENTS, ALLOWED_GETATTR
    normpath = posix._path_normpath  # pyright: ignore[reportAttributeAccessIssue] - C, so the code can't swap it
    prefix = posix.getcwd() + "/"  # the run's own directory; /tmp is shared

    def own_dir(path: object) -> bool:
        # Exact types only: a str subclass or a PathLike could answer differently to
        # the hook and to the open that follows.
        if _type(path) is _bytes:
            path = _bytes.decode(path, "utf-8", "surrogateescape")
        return _type(path) is _str and _str.startswith(normpath(path), prefix)

    def hook(event: str, args: tuple[object, ...]) -> None:
        if event in allowed:
            return
        if (
            event == "object.__getattr__"
            and _type(args[1]) is _str
            and args[1] in getattr_ok
        ):
            return
        if event == "open" and own_dir(args[0]):
            return
        raise _refused(f"refused by the sandbox: {event}")

    sys.addaudithook(hook)


def _safe_builtins() -> dict[str, object]:
    import builtins  # noqa: PLC0415

    modules = sys.modules

    def importer(
        name: str,
        globals: object = None,
        locals: object = None,
        fromlist: object = (),
        level: int = 0,
    ) -> object:
        del globals, locals
        if name in _DATE_HELPERS and isinstance(fromlist, list):
            # CPython's PyImport_Import: it drops this result and reads sys.modules
            # itself. An import statement passes None or a tuple, so it stays refused.
            return None
        if level != 0 or name.partition(".")[0] not in ALLOWED_MODULES:
            raise ImportError(f"import of {name} is not allowed in the sandbox")
        module = modules.get(name)
        if module is None:
            raise ImportError(f"{name} is not available in the sandbox")
        return module if fromlist else modules[name.partition(".")[0]]

    safe = dict(vars(builtins))
    for name in REMOVED_BUILTINS:
        safe.pop(name, None)
    safe["__import__"] = importer
    return safe


class _Sink:
    """Where the code's prints go: nowhere. Only the results reach stdout."""

    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        return None


def _error(exc: BaseException) -> dict[str, str]:
    try:
        text = f"{type(exc).__name__}: {exc}"
    except Exception:  # noqa: BLE001 - the code's own __str__ can raise
        text = type(exc).__name__
    return {"error": text[:ERROR_CHARS]}


def _run_calls(entry: object, calls: list[dict[str, object]]) -> list[str]:
    import datetime  # noqa: PLC0415
    import decimal  # noqa: PLC0415
    import json  # noqa: PLC0415

    def plain(value: object) -> str:
        if isinstance(value, decimal.Decimal):
            return str(value)
        if isinstance(value, datetime.date):
            return value.isoformat()
        raise TypeError(f"{type(value).__name__} is not JSON")

    out: list[str] = []
    for call in calls:
        try:
            if not callable(entry):
                raise TypeError("the entry is not a function")
            got = entry(call["record"], call["params"])
            if not isinstance(got, dict) or "outputs" not in got:
                raise TypeError("the entry must return {outputs, trace}")
            result = {"outputs": got["outputs"], "trace": got.get("trace")}
            out.append(json.dumps(result, default=plain, allow_nan=False))
        except BaseException as exc:  # noqa: BLE001 - every failure is that call's result
            out.append(json.dumps(_error(exc)))
    return out


def _write(data: bytes) -> None:
    import posix  # noqa: PLC0415

    view = memoryview(data)
    while view:
        view = view[posix.write(1, view) :]


def main() -> None:
    _set_limits()
    raw = sys.stdin.buffer.read()
    for name in _PRELOAD:
        __import__(name)
    import json  # noqa: PLC0415

    request = json.loads(raw)
    calls: list[dict[str, object]] = request["calls"]
    namespace: dict[str, object] = {"__name__": "sandbox_code"}
    try:
        code = compile(request["code"], "<code>", "exec")
    except Exception as exc:  # noqa: BLE001 - a syntax error fails every call
        failed = json.dumps(_error(exc))
        _write(f'{{"results":[{",".join([failed] * len(calls))}]}}'.encode())
        return
    _install_hook()
    namespace["__builtins__"] = _safe_builtins()
    sys.stdout = sys.stderr = _Sink()
    try:
        exec(code, namespace)  # noqa: S102 - the point of the sandbox
        results = _run_calls(namespace.get(request["entry"]), calls)
    except BaseException as exc:  # noqa: BLE001 - the module body failed every call
        results = [json.dumps(_error(exc))] * len(calls)
    _write(f'{{"results":[{",".join(results)}]}}'.encode())


if __name__ == "__main__":
    main()
    import posix

    posix._exit(0)
