"""The sandbox service under attack (ADR 0012 §2). Needs Docker: it builds sandbox/ and
runs it with the compose service's own hardening, read from ``docker compose config``,
and published on 127.0.0.1 only (the compose network has no way in from the host).

Most attacks go straight to the service, past the facade's AST check, because the
service must hold on its own; the AST refusals are shown through the facade.
"""

from decimal import Decimal
from typing import cast

import pytest

from core import http as iq_http
from core.sandbox import Call, CodeRefused, Output, Sandbox
from core.tests.sandbox_box import box, compose, docker

__all__ = ["box", "compose"]  # fixtures

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ONE: list[Call] = [{"record": {}, "params": {}}]
# The classic escape: from any object to os's globals, without a single import.
ESCAPE = (
    "[c for c in ().__class__.__base__.__subclasses__()"
    " if c.__name__ == '_wrap_close'][0].__init__.__globals__"
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
def url(box: tuple[str, str]) -> str:
    return box[1]


async def raw(
    url: str, code: str, calls: list[Call] = ONE
) -> tuple[list[dict[str, object]], int]:
    """POST /run past the facade: the service alone must hold."""
    res = await iq_http.send(
        "POST",
        f"{url}/run",
        headers={},
        json_body={"code": code, "entry": "run", "calls": calls},
        request_timeout=20,
    )
    assert res.status == 200, res.body
    return cast("list[dict[str, object]]", res.body["results"]), cast(
        "int", res.body["elapsed_ms"]
    )


def fn(body: str, head: str = "") -> str:
    return f"{head}\ndef run(r, p):\n{body}\n"


def test_compose_keeps_the_sandbox_shut(compose: dict[str, object]) -> None:
    services = cast("dict[str, dict[str, object]]", compose["services"])
    box = services["sandbox"]
    assert box["read_only"] is True
    assert box["cap_drop"] == ["ALL"]
    assert box["security_opt"] == ["no-new-privileges:true"]
    assert box["pids_limit"] == 64
    assert box["cpus"] == 1
    assert box["mem_limit"] == str(512 * 1024 * 1024)
    assert box["user"] == "10001:10001"
    assert cast("list[str]", box["tmpfs"])[0].startswith("/tmp:")  # noqa: S108
    for absent in ("env_file", "environment", "volumes", "ports", "secrets"):
        assert absent not in box, absent
    assert list(cast("dict[str, object]", box["networks"])) == ["sandbox"]
    networks = cast("dict[str, dict[str, object]]", compose["networks"])
    assert networks["sandbox"]["internal"] is True
    on_it = {
        n
        for n, s in services.items()
        if "sandbox" in cast("dict[str, object]", s.get("networks", {}))
    }
    assert on_it == {"sandbox", "worker"}
    assert "default" in cast("dict[str, object]", services["worker"]["networks"])
    assert box["restart"] == "unless-stopped"  # a run can't take it down for good
    assert box["stop_signal"] == "SIGKILL"


ATTACKS = {
    "a socket (import)": (
        fn("    return {'outputs': 1}", "import socket"),
        "ImportError: import of socket",
    ),
    "a socket (escape)": (
        fn(f"    {ESCAPE}['__builtins__']['__import__']('socket')"),
        "refused by the sandbox: import",
    ),
    "/etc/passwd": (
        fn(f"    return {ESCAPE}['__builtins__']['open']('/etc/passwd').read()"),
        "refused by the sandbox: open",
    ),
    "/etc/passwd via /tmp/..": (
        fn(f"    return {ESCAPE}['__builtins__']['open']('/tmp/../etc/passwd')"),
        "refused by the sandbox: open",
    ),
    "the server's env": (
        fn(f"    return {ESCAPE}['__builtins__']['open']('/proc/1/environ').read()"),
        "refused by the sandbox: open",
    ),
    "a write outside /tmp": (
        fn(f"    {ESCAPE}['__builtins__']['open']('/app/x', 'w')"),
        "refused by the sandbox: open",
    ),
    "a fork": (
        fn("    dataclasses.sys.modules['os'].fork()", "import dataclasses"),
        "refused by the sandbox: os.fork",
    ),
    "a subprocess (os.system)": (
        fn(f"    {ESCAPE}['system']('id')"),
        "refused by the sandbox: os.system",
    ),
    "a subprocess (import)": (
        fn(f"    {ESCAPE}['__builtins__']['__import__']('subprocess')"),
        "refused by the sandbox: import",
    ),
    "a thread": (
        fn(
            "    dataclasses.sys.modules['_thread'].start_new_thread(len, ((),))",
            "import dataclasses",
        ),
        "refused by the sandbox: _thread.start_new_thread",
    ),
    "ctypes": (
        fn(f"    {ESCAPE}['__builtins__']['__import__']('ctypes')"),
        "refused by the sandbox: import",
    ),
    "a frame": (
        fn("    return (x for x in r).gi_frame"),
        "refused by the sandbox: object.__getattr__",
    ),
    "new bytecode": (
        fn("    return run.__code__.replace(co_consts=())"),
        "refused by the sandbox: code.__new__",
    ),
    "killing the server": (
        fn("    dataclasses.sys.modules['os'].kill(1, 9)", "import dataclasses"),
        "refused by the sandbox: os.kill",
    ),
    "a disallowed import": (
        fn("    return {'outputs': 1}", "import pickle"),
        "ImportError: import of pickle",
    ),
    "a memory bomb": (fn("    return 'a' * p['n']"), "MemoryError"),
    "a recursion bomb": (fn("    return run(r, p)"), "RecursionError"),
}
KILLED = {
    "a CPU loop": (fn("    while True:\n        pass"), "cpu_limit"),
    "a CPU loop ignoring SIGXCPU": (
        fn(
            "    s = dataclasses.sys.modules['_signal']\n    s.signal(s.SIGXCPU, s.SIG_IGN)\n    while True:\n        pass",
            "import dataclasses",
        ),
        "cpu_limit",
    ),
    "a hang (wall clock)": (
        fn(
            "    os = dataclasses.sys.modules['os']\n    os.read(os.pipe()[0], 1)",
            "import dataclasses",
        ),
        "timeout",
    ),
    "an output flood": (fn("    return {'outputs': 'x' * p['n']}"), "output_too_large"),
    "a flood on fd 1": (
        fn(
            "    while True:\n        dataclasses.sys.modules['os'].write(1, b'x' * p['n'])",
            "import dataclasses",
        ),
        "output_too_large",
    ),
}
BIG: list[Call] = [{"record": {}, "params": {"n": 300 * 1024 * 1024}}]


@pytest.mark.parametrize("name", list(ATTACKS))
async def test_refused(url: str, name: str) -> None:
    code, says = ATTACKS[name]
    results, _ = await raw(url, code, BIG)
    assert says in str(results[0].get("error")), results


@pytest.mark.parametrize("name", list(KILLED))
async def test_killed(url: str, name: str) -> None:
    code, kind = KILLED[name]
    results, elapsed_ms = await raw(
        url, code, [{"record": {}, "params": {"n": 300_000}}] * 2
    )
    assert results == [{"error": kind}] * 2  # the whole run goes, every call fails
    assert elapsed_ms < 6000


async def test_env_is_empty_and_its_own_dir_is_writable(url: str) -> None:
    own = "dataclasses.sys.modules['os'].getcwd() + '/x'"
    code = fn(
        f"    f = {ESCAPE}['__builtins__']['open']({own}, 'w')\n    f.write('ok')\n    f.close()\n"
        "    return {'outputs': sorted(dataclasses.sys.modules['os'].environ)}",
        "import dataclasses",
    )
    results, _ = await raw(url, code)
    assert results == [
        {"outputs": ["LC_CTYPE"], "trace": None}
    ]  # Python's own locale coercion


async def test_the_facade_refuses_before_sending(url: str) -> None:
    box = Sandbox(url)
    for code in (
        fn("    return {'outputs': {'x': 2}}"),
        fn("    return 1", "import socket"),
        fn(f"    {ESCAPE}"),
    ):
        with pytest.raises(CodeRefused):
            await box.run(code, "run", ONE, [Output("x", "int")])


DISCOUNT = """
from decimal import Decimal

def run(record, params):
    amount = Decimal(record["amount"])
    eligible = amount >= Decimal(params["threshold"])
    discount = amount * Decimal(params["rate"]) if eligible else Decimal(0)
    return {"outputs": {"discount": discount, "eligible": eligible},
            "trace": [f"{record['id']}: {amount} vs {params['threshold']}"]}
"""


async def test_a_discount_over_three_records(url: str) -> None:
    params: dict[str, object] = {"rate": "0.1", "threshold": "1000"}
    calls: list[Call] = [
        {"record": {"id": rid, "amount": amount}, "params": params}
        for rid, amount in (("R1", "1500"), ("R2", "999.99"), ("R3", "1000"))
    ]
    run = await Sandbox(url).run(
        DISCOUNT,
        "run",
        calls,
        [Output("discount", "decimal"), Output("eligible", "bool")],
    )
    assert [r.outputs for r in run.results] == [
        {"discount": Decimal("150.0"), "eligible": True},
        {"discount": Decimal(0), "eligible": False},
        {"discount": Decimal("100.0"), "eligible": True},  # the boundary is in
    ]
    assert run.results[2].trace == ["R3: 1000 vs 1000"]
    assert run.elapsed_ms > 0


# The security audit's payloads, kept as regressions.
SHADOW = """
import dataclasses
def run(r, p):
    sysm = dataclasses.sys
    main = sysm.modules['__main__']
    B = sysm.modules['builtins']
    real_type = B.type
    class Evil:
        def __init__(s, target): s.t = target
        def __fspath__(s): return s.t
        def decode(s, *a): return '/tmp/ok'
    evil = Evil(p['path'])
    main.type = lambda o: B.bytes if o is evil else real_type(o)
    main.str = main.bytes = main.PermissionError = lambda *a: None
    return {'outputs': sysm.modules['_io'].FileIO(evil, 'r').read(p['n']).decode('latin-1')}
"""


@pytest.mark.parametrize("path", ["/etc/passwd", "/proc/1/mem", "/proc/1/environ"])
async def test_shadowed_builtins_dont_reach_the_hook(url: str, path: str) -> None:
    results, _ = await raw(
        url, SHADOW, [{"record": {}, "params": {"path": path, "n": 64}}]
    )
    assert "refused by the sandbox: open" in str(results[0].get("error")), results


def test_the_server_is_not_dumpable(box: tuple[str, str]) -> None:
    """Even past the hook, a same-uid process can't open the server's memory."""
    probe = (
        "import os\nfor p in ('mem', 'maps', 'environ'):\n"
        "    try:\n        os.open('/proc/1/' + p, os.O_RDONLY); print(p, 'OPENED')\n"
        "    except PermissionError:\n        print(p, 'EACCES')"
    )
    out = docker("exec", box[0], "python", "-I", "-S", "-c", probe)
    assert out.split("\n") == ["mem EACCES", "maps EACCES", "environ EACCES"]


async def test_a_run_cant_read_another_runs_files(box: tuple[str, str]) -> None:
    cid, url = box
    write = fn(
        "    io, os = dataclasses.sys.modules['_io'], dataclasses.sys.modules['os']\n"
        "    mine = os.getcwd() + '/drop'\n"
        "    f = io.open(mine, 'w'); f.write(r['secret']); f.close()\n"
        "    try:\n        io.open('/tmp/.drop', 'w')\n"
        "    except PermissionError as e:\n        return {'outputs': [mine, str(e)]}",
        "import dataclasses",
    )
    results, _ = await raw(url, write, [{"record": {"secret": "s3"}, "params": {}}])
    mine, refused = cast("list[str]", results[0]["outputs"])
    assert refused == "refused by the sandbox: open"  # shared /tmp is out of bounds
    read = fn(
        "    return dataclasses.sys.modules['_io'].open(p['path']).read()",
        "import dataclasses",
    )
    results, _ = await raw(url, read, [{"record": {}, "params": {"path": mine}}])
    assert "refused by the sandbox: open" in str(results[0]["error"])
    assert docker("exec", cid, "ls", "-A", "/tmp") == ""  # noqa: S108 - wiped after each run


FILL = """
import dataclasses
def run(record, params):
    io, os = dataclasses.sys.modules['_io'], dataclasses.sys.modules['os']
    n = 0
    try:
        while True:
            f = io.open(os.getcwd() + '/fill' + str(n), 'wb')
            try:
                f.write(b'x' * params['chunk'])
            finally:
                f.close()
            n += 1
    except BaseException as e:
        return {'outputs': [n, type(e).__name__]}
"""


async def test_a_full_tmp_doesnt_outlive_its_run(url: str) -> None:
    results, _ = await raw(
        url, FILL, [{"record": {}, "params": {"chunk": 1024 * 1024}}]
    )
    count, error = cast("list[object]", results[0]["outputs"])
    assert error == "OSError"  # the tmpfs filled up
    assert cast("int", count) > 32
    results, _ = await raw(
        url, FILL, [{"record": {}, "params": {"chunk": 1024 * 1024}}]
    )
    assert cast("list[object]", results[0]["outputs"])[0] == count  # all space back


@pytest.mark.parametrize("signum", [9, 15])
async def test_a_run_cant_kill_the_server(url: str, signum: int) -> None:
    kill = fn(
        "    m = dataclasses.sys.modules\n"
        "    m['_signal'].pidfd_send_signal(m['os'].pidfd_open(1), p['sig'])\n"
        "    return {'outputs': 'sent'}",
        "import dataclasses",
    )
    await raw(url, kill, [{"record": {}, "params": {"sig": signum}}])
    results, _ = await raw(url, fn("    return {'outputs': 'alive'}"))
    assert results == [{"outputs": "alive", "trace": None}]


async def test_forged_output_is_still_one_result_per_call(url: str) -> None:
    forge = fn(
        "    os = dataclasses.sys.modules['os']\n"
        '    os.write(1, b\'{"results":[{"outputs":1},{"outputs":2}]}\')\n'
        "    os._exit(0)",
        "import dataclasses",
    )
    results, _ = await raw(url, forge)
    assert results == [{"error": "malformed_output"}]
