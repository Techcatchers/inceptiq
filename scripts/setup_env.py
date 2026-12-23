#!/usr/bin/env python3
"""Write the settings file (.env) INCEPTIQ starts from: random passwords, and your model keys.

    python3 scripts/setup_env.py                          on your own machine
    python3 scripts/setup_env.py --domain iq.example.com  on a server (docs/deployment.md)

It asks for what it needs, never prints a key, and never replaces a file that is already there.
Standard library only, so it runs before anything is installed (Python 3.9 or later).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import sys
from pathlib import Path

MODELS = {
    "anthropic-gemini": ("", ("ANTHROPIC_API_KEY", "GEMINI_API_KEY")),
    "gemini": ("gemini", ("GEMINI_API_KEY",)),
    "vertex": ("vertex", ("GCP_PROJECT",)),
}
"""Each choice's IQ_MODELS value and the variables its file in config/ needs."""
CHOICES = [
    ("anthropic-gemini", "Anthropic + Gemini API keys (recommended)"),
    ("gemini", "One Gemini API key"),
    ("vertex", "Google Cloud (Vertex AI), no API key"),
]
PLACEHOLDER = "replace-me"
"""Keeps the app starting without a real key; AI requests then fail and say so."""
SAMPLE_USERS = ("comp", "finance", "salesops", "hrlegal", "dev")
SAMPLE_VIEWERS = ("cio", "cfo")
"""The sample project's people (synthetic/cr1042.py): each signs off for a department."""
DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)*[a-z0-9-]+$")


def password() -> str:
    return secrets.token_urlsafe(18).replace("-", "x").replace("_", "y")


def users(*, sample: bool) -> dict[str, dict[str, str]]:
    made = {"admin": {"password": password(), "role": "admin"}}
    if sample:
        for login in SAMPLE_USERS:
            made[login] = {"password": password(), "role": "editor"}
        for login in SAMPLE_VIEWERS:
            made[login] = {"password": password(), "role": "viewer"}
    return made


def ask_models() -> str:
    print("Which AI models should INCEPTIQ use?")
    for number, (_, label) in enumerate(CHOICES, 1):
        print(f"  {number}. {label}")
    while True:
        answer = input("Choose 1, 2 or 3 [1]: ").strip() or "1"
        if answer in {"1", "2", "3"}:
            return CHOICES[int(answer) - 1][0]


def ask_value(name: str) -> str:
    """The variable from the environment, else typed (a key is never shown)."""
    if found := os.environ.get(name, "").strip():
        print(f"  {name}: taken from your environment")
        return found
    ask = getpass.getpass if name.endswith("_KEY") else input
    return ask(f"  {name} (Enter to add it later): ").strip() or PLACEHOLDER


def render(
    models: str,
    values: dict[str, str],
    people: dict[str, dict[str, str]],
    domain: str | None,
) -> str:
    name, _ = MODELS[models]
    where = (
        [
            "# ---- This server ----",
            f"IQ_DOMAIN={domain}",
            f"POSTGRES_PASSWORD={password()}",
        ]
        if domain
        else [
            "# ---- Address and data (docker-compose.yml) ----",
            "ENVIRONMENT=development",
            "IQ_PUBLIC_URL=http://localhost:3000",
            "DATABASE_URL=postgresql+psycopg://inceptiq:inceptiq@localhost:5432/inceptiq",
            "REDIS_URL=redis://localhost:6379/0",
            "# The sample project's database runs on this network.",
            "IQ_DB_ALLOWED_NETWORKS=172.30.0.0/24",
        ]
    )
    lines = [
        "# Written by scripts/setup_env.py. Keep this file private and never commit it.",
        "# .env.example explains every setting.",
        "",
        *where,
        "",
        "# ---- Sign-in: username -> password and role (admin, editor or viewer) ----",
        "UI_AUTH_USERS_JSON=" + json.dumps(people, separators=(",", ":")),
        "",
        "# ---- AI models (config/models*.yaml) ----",
        *([f"IQ_MODELS={name}"] if name else []),
        *(f"{key}={value}" for key, value in values.items()),
        *(["IQ_GCLOUD_DIR=${HOME}/.config/gcloud"] if models == "vertex" else []),
        "",
        "# ---- Systems to connect (docs/connectors.md) ----",
        'IQ_PLUGINS_ENABLED=["database","azure_devops"]',
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write INCEPTIQ's settings file (.env)."
    )
    parser.add_argument("--models", choices=sorted(MODELS))
    parser.add_argument(
        "--domain", help="a server's own domain, such as iq.example.com"
    )
    parser.add_argument("--file", type=Path, default=Path(".env"))
    parser.add_argument(
        "--no-input",
        action="store_true",
        help="ask nothing: keys come from the environment, or are left to add later",
    )
    args = parser.parse_args()
    domain = args.domain.lower() if args.domain else None
    if domain and not DOMAIN.match(domain):
        parser.error("--domain is a host name only, such as iq.example.com")
    file: Path = args.file
    if file.exists():
        print(f"{file} is already there, so nothing was changed.")
        print("To start over, move it away first.")
        return 1

    asks = not args.no_input
    models = args.models or (ask_models() if asks else "anthropic-gemini")
    _, names = MODELS[models]
    values = {
        name: ask_value(name) if asks else os.environ.get(name, "") or PLACEHOLDER
        for name in names
    }
    if bad := [n for n, v in values.items() if not re.fullmatch(r"[\w.\-:]+", v)]:
        print(f"{', '.join(bad)} has a character a key never has. Nothing was written.")
        return 1
    people = users(sample=domain is None)
    # Made private from the start: never readable by others, even for a moment.
    with os.fdopen(
        os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        f.write(render(models, values, people, domain))

    print(f"\nWrote {file}.")
    print(f"  Sign in as: admin   password: {people['admin']['password']}")
    if domain is None:
        print(
            "  The sample people's passwords are in the file too, for trying sign-offs."
        )
    if missing := [name for name, value in values.items() if value == PLACEHOLDER]:
        print(f"  Still to add: {', '.join(missing)}. Until then, AI requests fail.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
