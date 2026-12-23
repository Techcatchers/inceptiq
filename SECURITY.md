# Security policy

## Reporting a vulnerability

Please **don't open a public issue** for a security problem. Use GitHub's private reporting instead: [report a vulnerability](https://github.com/Techcatchers/inceptiq/security/advisories/new). Include what you found, how to reproduce it, and what it could let someone do.

Reports are read as soon as a maintainer can. Fixes are released on `main` and described in a security advisory, with credit to you if you'd like it.

## Supported versions

INCEPTIQ is pre-1.0. Only the latest version on `main` gets security fixes.

## Running it safely

- Never commit `.env`. It holds your passwords, your model keys and any connector secrets.
- The local stack is for one machine. Before anyone else can reach it, follow the deployment guide: HTTPS, your own passwords, and no database port open to the internet.
- Connectors only need read access. Give them read-only credentials.
- Model-written code runs in the `sandbox` container, which has no network access, no secrets and no writable disk apart from a small temporary folder. Keep it that way if you change the Compose files.
