#!/usr/bin/env python3
"""Check a running docker-compose.prod.yml from the outside, as a browser would meet it:
HTTPS, the site, the security headers, the API behind sign-in, and a sign-in. It changes
nothing. Standard library only.

    python3 scripts/smoke_prod.py                        reads .env for the address and admin
    python3 scripts/smoke_prod.py --env-file <file>
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def settings(file: Path) -> dict[str, str]:
    lines = file.read_text(encoding="utf-8").splitlines()
    pairs = [line.partition("=") for line in lines if not line.startswith("#")]
    return {name: value for name, _, value in pairs if name}


class Site:
    def __init__(self, domain: str) -> None:
        self.base = f"https://{domain}"
        context = ssl.create_default_context()
        if domain == "localhost":  # Caddy signs localhost itself; no public CA can
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self.open = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=context)
        ).open

    def get(
        self, path: str, body: object = None, token: str = ""
    ) -> tuple[int, dict[str, str], bytes]:
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(  # noqa: S310 - https, from the settings
            self.base + path, data=data, headers=headers
        )
        try:
            with self.open(request, timeout=20) as reply:
                return reply.status, _lower(reply.headers.items()), reply.read()
        except urllib.error.HTTPError as refused:
            return refused.code, _lower(refused.headers.items()), refused.read()

    def wait(self, seconds: int = 90) -> str:
        """Until the site answers: the first certificate can take a minute. Returns why
        it never did, or nothing."""
        until = time.monotonic() + seconds
        while True:
            try:
                self.get("/")
            except OSError as problem:  # refused, no such name, no certificate yet
                if time.monotonic() > until:
                    return str(problem)
                time.sleep(3)
            else:
                return ""


def _lower(items: list[tuple[str, str]]) -> dict[str, str]:
    return {name.lower(): value for name, value in items}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a running production stack.")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    values = settings(parser.parse_args().env_file)
    site = Site(values["IQ_DOMAIN"])
    if problem := site.wait():
        print(f"FAIL {site.base} doesn't answer: {problem}")
        print("Check the DNS record, ports 80 and 443, and the web service's logs.")
        return 1
    users = json.loads(values["UI_AUTH_USERS_JSON"])
    login = next(name for name, user in users.items() if user["role"] == "admin")
    failed = 0

    def check(what: str, *, ok: bool) -> None:
        nonlocal failed
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {what}")

    status, headers, page = site.get("/")
    check("the site answers over HTTPS", ok=status == 200 and b"<html" in page)
    check(
        "it sends the security headers",
        ok="max-age" in headers.get("strict-transport-security", "")
        and headers.get("x-frame-options") == "DENY",
    )
    status, headers, _ = site.get("/no-such-page")
    check("an unknown page is a 404", ok=status == 404)
    check("with the security headers too", ok=headers.get("x-frame-options") == "DENY")
    status, headers, _ = site.get("/_next/static/no-such-file.js")
    check(
        "a missing script isn't remembered",
        ok=status == 404 and headers.get("cache-control") == "no-store",
    )
    check("the API is healthy", ok=site.get("/api/health")[0] == 200)
    check("data needs a sign-in", ok=site.get("/api/projects")[0] == 401)
    wrong = {"username": login, "password": "not-the-password"}
    check(
        "a wrong password is refused", ok=site.get("/api/auth/login", wrong)[0] == 401
    )
    right = {"username": login, "password": users[login]["password"]}
    status, headers, body = site.get("/api/auth/login", right)
    check("the admin signs in", ok=status == 200)
    cookie = headers.get("set-cookie", "").lower()
    check(
        "the session cookie is Secure and HttpOnly",
        ok="secure" in cookie and "httponly" in cookie,
    )
    token = json.loads(body).get("token", "") if status == 200 else ""
    check("and reads data", ok=site.get("/api/projects", token=token)[0] == 200)
    print(f"\n{failed} failed" if failed else "\nEverything answers as it should.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
