"""The sandbox service (ADR 0012 §2): runs PROTOLAB's model-written code on records.

``POST /run {code, entry, calls: [{record, params}]}`` (at most 500 calls) answers
``{results: [{outputs, trace} | {error}], elapsed_ms}``, one result per call. Each
request is a fresh ``python -I -S child.py`` with an empty env and its own working
directory, killed with its whole process group after 5 s. Its stdout is read up to
256 KB; past that the run is killed. A run that fails as a whole (``timeout``,
``cpu_limit``, ``output_too_large``, ``crashed``, ``malformed_output``) fails each call
with that kind. ``child.py`` sets the rlimits and the audit hook.

Standard library only, and it holds no secret: compose gives it no env file, no volume
and a network with no way out. One request at a time: each run may use most of the
container's memory.
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CHILD = str(Path(__file__).with_name("child.py"))
PORT = 8080
MAX_BODY = 4 * 1024 * 1024
MAX_CODE = 100_000
MAX_CALLS = 500
MAX_STDOUT = 256 * 1024
WALL_S = 5.0
IO_DEADLINE_S = 10.0  # to read a request, and again to write its answer
PR_SET_DUMPABLE = 4
TMP = Path("/tmp")  # noqa: S108 - the container's own tmpfs, emptied after each run


def problem(request: object) -> str | None:
    """Why ``request`` isn't a run, or None."""
    if not isinstance(request, dict):
        return "the body must be a JSON object"
    code, entry, calls = request.get("code"), request.get("entry"), request.get("calls")
    if not isinstance(code, str) or len(code) > MAX_CODE:
        return f"code must be a string of at most {MAX_CODE} characters"
    if not isinstance(entry, str) or not entry.isidentifier() or entry.startswith("_"):
        return "entry must be a public function name"
    if not isinstance(calls, list) or not 1 <= len(calls) <= MAX_CALLS:
        return f"calls must be a list of 1 to {MAX_CALLS} calls"
    for call in calls:
        if not (
            isinstance(call, dict)
            and set(call) == {"record", "params"}
            and isinstance(call["record"], dict)
            and isinstance(call["params"], dict)
        ):
            return "each call must be {record: {...}, params: {...}}"
    return None


def _kill(proc: subprocess.Popen[bytes]) -> None:
    with suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)  # its own session: the whole group goes


def _execute(payload: bytes, workdir: str) -> tuple[bytes, str | None]:
    """Run the child; returns its stdout, or the kind of failure that ended it."""
    proc = subprocess.Popen(  # noqa: S603 - a fixed argv, no shell
        [sys.executable, "-I", "-S", CHILD],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={},
        cwd=workdir,
        start_new_session=True,
    )
    timed_out = threading.Event()

    def on_wall_clock() -> None:
        timed_out.set()
        _kill(proc)

    timer = threading.Timer(WALL_S, on_wall_clock)
    timer.start()
    assert proc.stdin is not None  # noqa: S101 - PIPEs above
    assert proc.stdout is not None  # noqa: S101
    try:
        with suppress(BrokenPipeError):
            proc.stdin.write(payload)
            proc.stdin.close()
        out = proc.stdout.read(MAX_STDOUT + 1)
        flooded = len(out) > MAX_STDOUT
        if flooded:
            _kill(proc)
        proc.stdout.close()
        code = proc.wait()
    finally:
        timer.cancel()
        _kill(proc)
    if timed_out.is_set():
        return b"", "timeout"
    if flooded:
        return b"", "output_too_large"
    # SIGKILL not ours: the hard CPU limit, when the code ignored SIGXCPU.
    if code in (-signal.SIGXCPU, -signal.SIGKILL):
        return b"", "cpu_limit"
    return out, None if code == 0 else "crashed"


def _results(out: bytes, count: int) -> list[object] | None:
    """The child's results, kept to their two shapes; None when it didn't answer."""
    try:
        results = json.loads(out)["results"]
    except ValueError, TypeError, KeyError:
        return None
    if not isinstance(results, list) or len(results) != count:
        return None
    kept: list[object] = []
    for item in results:
        if isinstance(item, dict) and isinstance(item.get("error"), str):
            kept.append({"error": item["error"]})
        elif isinstance(item, dict) and "outputs" in item:
            kept.append({"outputs": item["outputs"], "trace": item.get("trace")})
        else:
            return None
    return kept


def _wipe_tmp() -> None:
    """Empty /tmp, so nothing a run left (or filled it with) reaches the next."""
    for entry in TMP.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            entry.unlink(missing_ok=True)


def run(request: dict[str, object]) -> dict[str, object]:
    """One run, already checked by :func:`problem`."""
    calls = request["calls"]
    assert isinstance(calls, list)  # noqa: S101 - problem() checked it
    payload = json.dumps(request).encode()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=TMP) as workdir:
        out, failure = _execute(payload, workdir)
    _wipe_tmp()
    results = None if failure else _results(out, len(calls))
    if results is None:
        results = [{"error": failure or "malformed_output"}] * len(calls)
    elapsed_ms = round((time.monotonic() - started) * 1000)
    return {"results": results, "elapsed_ms": elapsed_ms}


class Handler(BaseHTTPRequestHandler):
    """One request at a time. A client that trickles its request or reads its answer
    slowly is cut off at ``IO_DEADLINE_S`` in total, so it can't hold the one thread."""

    timeout = IO_DEADLINE_S

    def _arm(self) -> None:
        def cut_off() -> None:
            with suppress(OSError):
                self.connection.shutdown(socket.SHUT_RDWR)

        self._deadline = threading.Timer(IO_DEADLINE_S, cut_off)
        self._deadline.start()

    def setup(self) -> None:
        super().setup()
        self._arm()

    def finish(self) -> None:
        self._deadline.cancel()
        with suppress(OSError):
            super().finish()

    def _answer(self, status: int, body: dict[str, object]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        if self.path != "/run":
            self._answer(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._answer(411, {"error": "Content-Length is required"})
            return
        if not 0 < length <= MAX_BODY:
            self._answer(413, {"error": f"the body must be 1 to {MAX_BODY} bytes"})
            return
        try:
            request = json.loads(self.rfile.read(length))
        except ValueError, RecursionError:  # too deep, or an int over 4300 digits
            self._answer(400, {"error": "the body must be JSON"})
            return
        why = problem(request)
        if why is not None:
            self._answer(400, {"error": why})
            return
        self._deadline.cancel()  # the run has its own wall clock
        answer = run(request)
        self._arm()
        self._answer(200, answer)

    def log_message(self, format: str, *args: object) -> None:
        """Silent: the caller (core/sandbox.py) logs each run, without its contents."""


def _not_dumpable() -> None:
    """``PR_SET_DUMPABLE`` 0: a run, same uid, then gets EACCES on /proc/1/mem, maps and
    environ, so it can't read or write this process, which holds other runs' records.
    The server's own code, never the child's. No signal handler either: as PID 1 the
    kernel then drops a run's SIGTERM or SIGKILL (compose stops it with SIGKILL)."""
    import ctypes  # noqa: PLC0415 - Linux only, the server's own call

    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        sys.exit(f"prctl(PR_SET_DUMPABLE, 0) failed: errno {ctypes.get_errno()}")


def main() -> None:
    _not_dumpable()
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()  # noqa: S104 - in its container


if __name__ == "__main__":
    main()
