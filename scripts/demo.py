#!/usr/bin/env python3
"""``make demo``: a sample project to try, on the local stack (``make up``).

It starts the sample business database, then does through INCEPTIQ's own API what an admin
does in the app: name the company, make a project, connect the database. Last it loads the
sample's worked examples, decisions, glossary and people. Every value is invented. Run it
again whenever you like: what is already there is kept.

Standard library only (Python 3.9 or later).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "synthetic" / "out" / "erp_db.sql"
COMPANY = {"slug": "kestrel-co", "name": "Kestrel Co"}
PROJECT = "Commission FY27"
SLUG = "commission-fy27"
DATABASE = {
    "engine": "mysql",
    "host": "demo-erpdb",
    "port": 3306,
    "database": "erp_demo",
    "user": "iq_reader",
    "tls": "off",
}
READER_PASSWORD = "iq-reader-local"  # noqa: S105 - synthetic/erp_db.py's, invented rows only


class DemoError(Exception):
    """A step that can't go on, in words for the person running it."""


class Api:
    def __init__(self, base: str) -> None:
        self.base = base
        self.token = ""

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        form: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        headers = {"Accept": "application/json"}
        data = None
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if form is not None:
            edge = uuid.uuid4().hex
            headers["Content-Type"] = f"multipart/form-data; boundary={edge}"
            parts = [
                f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                for k, v in form.items()
            ]
            data = ("".join(parts) + f"--{edge}--\r\n").encode()
        elif body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        request = urllib.request.Request(  # noqa: S310 - the local address below
            self.base + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:  # noqa: S310
                raw = reply.read()
                return reply.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as refused:
            raw = refused.read()
            try:
                return refused.code, json.loads(raw)
            except ValueError:
                return refused.code, {"detail": raw.decode(errors="replace")[:200]}

    def need(self, method: str, path: str, **kwargs: Any) -> Any:
        status, reply = self.call(method, path, **kwargs)
        if status >= 400:
            detail = (reply or {}).get("detail", "")
            raise DemoError(f"{method} {path} answered {status}: {detail}")
        return reply


def compose(*args: str, capture: bool = False) -> str:
    done = subprocess.run(  # noqa: S603 - fixed arguments
        ["docker", "compose", *args],  # noqa: S607 - docker from the PATH
        cwd=ROOT,
        text=True,
        check=False,
        stdout=subprocess.PIPE if capture else None,
    )
    if done.returncode:
        raise DemoError(f"`docker compose {' '.join(args[:4])} ...` failed")
    return done.stdout or ""


def admin(env_file: Path) -> tuple[str, str]:
    """The first admin in the settings file."""
    if not env_file.is_file():
        raise DemoError(f"{env_file} isn't there: run python3 scripts/setup_env.py")
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("UI_AUTH_USERS_JSON="):
            users = json.loads(line.split("=", 1)[1])
            for login, user in users.items():
                if user["role"] == "admin":
                    return login, user["password"]
    raise DemoError(f"{env_file} has no admin in UI_AUTH_USERS_JSON")


def wait_for(api: Api, seconds: int = 180) -> None:
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            if api.call("GET", "/api/health")[0] == 200:
                return
        except OSError:
            pass  # not listening yet
        time.sleep(2)
    raise DemoError("the app didn't answer: see `docker compose logs api`")


def read_tables(api: Api, where: str, row: dict[str, Any]) -> None:
    """Put the sample's tables in scope and the connection on, as the connect form's last
    step does, and wait until each is read. A run that failed before is read again."""
    tables = [r["ref"] for r in row["resources"]]
    one = f"{where}/{row['id']}"
    if not row["enabled"]:
        body = {"scope": {"all": False, "resources": tables}, "enabled": True}
        row = api.need("PUT", one, body=body)
    elif unread(row, tables):
        api.need("POST", f"{one}/sync", body={})
    for _ in range(90):
        if not unread(row, tables):
            print(f"  {len(tables)} tables read")
            return
        time.sleep(1)
        row = next(c for c in api.need("GET", where) if c["id"] == row["id"])
    raise DemoError(
        f"{', '.join(unread(row, tables))} not read: see `docker compose logs worker`,"
        " then run this again"
    )


def unread(row: dict[str, Any], tables: list[str]) -> list[str]:
    """The tables whose last read isn't a good one."""
    states = row["sync"].get("resources", {})
    good = {"ok", "unchanged"}
    return [t for t in tables if states.get(t, {}).get("status") not in good]


def main() -> int:
    parser = argparse.ArgumentParser(description="Add the sample project.")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()
    login, password = admin(args.env_file)
    api = Api(args.url)
    wait_for(api)

    print("Starting the sample business database...")
    SQL.parent.mkdir(parents=True, exist_ok=True)
    run = ("run", "--rm", "--no-deps", "-T", "api", "python", "-m")
    SQL.write_text(
        compose(*run, "synthetic.erp_db", "--out", "/dev/stdout", capture=True),
        encoding="utf-8",
    )
    compose("--profile", "dbs", "up", "-d", "--wait", "demo-erpdb")

    body = {"username": login, "password": password}
    api.token = api.need("POST", "/api/auth/login", body=body)["token"]

    if api.call("GET", "/api/org")[0] == 404:
        api.need("PUT", "/api/org", body=COMPANY)
    projects = api.need("GET", "/api/projects")
    project = next((p for p in projects if p["slug"] == SLUG), None)
    if project is None:
        project = api.need("POST", "/api/projects", body={"name": PROJECT})
    where = f"/api/projects/{project['id']}/connections"

    print("Loading the examples, decisions, glossary and people...")
    compose(
        *("exec", "-T", "api", "sh", "-c"),
        "python -m synthetic.cr1042 --out /tmp/cr1042.json"
        f" && python -m core.db.seed /tmp/cr1042.json --project {project['slug']}",
    )
    found = [c for c in api.need("GET", where) if c["plugin_id"] == "database"]
    if not found:
        print("Connecting the sample database...")
        form = {
            "config": json.dumps(DATABASE),
            "secrets": json.dumps({"password": READER_PASSWORD}),
        }
        found = [api.need("POST", f"{where}/database/credentials", form=form)]
    read_tables(api, where, found[0])

    print(f"\nThe sample project is ready: {PROJECT}, at http://localhost:3000")
    print(f"  Sign in as {login}. The password is in {args.env_file.name}.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DemoError as problem:
        sys.exit(f"demo: {problem}")
