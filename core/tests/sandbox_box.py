"""The sandbox service running in Docker for integration tests (ADR 0012 §2): built from
``sandbox/`` and run with the compose service's own hardening, read from ``docker
compose config``, published on 127.0.0.1 only (the compose network has no way in from
the host). ``box`` is module-scoped: one container per test module."""

import http.client
import json
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "inceptiq-sandbox:test"
READY_S = 30.0


def docker(*args: str) -> str:
    exe = shutil.which("docker")
    if exe is None:
        pytest.fail("the sandbox's integration tests need Docker")
    res = subprocess.run(  # noqa: S603 - a fixed argv, no shell
        [exe, *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if res.returncode != 0:
        pytest.fail(f"docker {args[0]} failed: {res.stderr.strip()[-500:]}")
    return res.stdout.strip()


@pytest.fixture(scope="module")
def compose() -> dict[str, object]:
    return cast(
        "dict[str, object]", json.loads(docker("compose", "config", "--format", "json"))
    )


def hardening(service: dict[str, object]) -> list[str]:
    """The compose service's limits as ``docker run`` flags."""
    flags = ["--read-only"] if service.get("read_only") else []
    for opt, key in (
        ("--tmpfs", "tmpfs"),
        ("--cap-drop", "cap_drop"),
        ("--security-opt", "security_opt"),
    ):
        flags += [
            f for value in cast("list[str]", service.get(key, [])) for f in (opt, value)
        ]
    for opt, key in (
        ("--user", "user"),
        ("--pids-limit", "pids_limit"),
        ("--cpus", "cpus"),
        ("--memory", "mem_limit"),
    ):
        if key in service:
            flags += [opt, str(service[key])]
    return flags


def ready(port: int) -> bool:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("POST", "/run", "{}", {"Content-Type": "application/json"})
        return conn.getresponse().status == 400
    except OSError:
        return False
    finally:
        conn.close()  # a failed attempt mid-start left the socket open (ResourceWarning)


@pytest.fixture(scope="module")
def box(compose: dict[str, object]) -> Iterator[tuple[str, str]]:
    """The running sandbox: its container ID and URL."""
    service = cast("dict[str, dict[str, object]]", compose["services"])["sandbox"]
    docker("build", "-q", "-t", IMAGE, "sandbox")
    cid = docker(
        "run", "-d", "--rm", "-p", "127.0.0.1::8080", *hardening(service), IMAGE
    )
    try:
        port = int(docker("port", cid, "8080").splitlines()[0].rpartition(":")[2])
        deadline = time.monotonic() + READY_S
        while not ready(port):
            if time.monotonic() > deadline:
                pytest.fail("the sandbox didn't start")
            time.sleep(0.2)  # a readiness poll, not a fixed wait
        yield cid, f"http://127.0.0.1:{port}"
    finally:
        docker("rm", "-f", cid)
