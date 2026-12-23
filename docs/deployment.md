# Put INCEPTIQ on a server

This guide runs INCEPTIQ on one Linux server with Docker, on your own domain, with automatic HTTPS. The whole app is on that server: the site, the API, the worker, Postgres, Redis and the sandbox. Only ports 80 and 443 are open.

Two other ways in: to try it on your own machine, use the [README](../README.md#try-it). For Google Cloud with managed services, there's Terraform in [`infra/terraform/gcp`](../infra/terraform/gcp/README.md), which CI validates but nobody has yet applied from this repo.

## What you need

- **A Linux server** with [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/) (2.24 or later), 4 CPUs, 8 GB of memory and 40 GB of disk. Take 16 GB of memory if you'll connect large code repositories: reading one of about a million lines takes 1.2 GB.
- **A domain name** whose DNS A record points at the server, such as `iq.example.com`.
- **Ports 80 and 443** open to the people who'll use it. Port 80 is needed too: the certificate check uses it.
- **Model keys:** an [Anthropic](https://console.anthropic.com/settings/keys) and a [Gemini](https://aistudio.google.com/apikey) API key, or a Gemini key alone.

## 1. Start it

```sh
git clone https://github.com/Techcatchers/inceptiq.git && cd inceptiq
python3 scripts/setup_env.py --domain iq.example.com
docker compose -f docker-compose.prod.yml up -d --build --wait
python3 scripts/smoke_prod.py
```

The setup script asks for your model keys, makes random passwords, and writes them to `.env`, readable only by you. It prints the `admin` password once. The first build takes about ten minutes. The last command checks the site from the outside: HTTPS, the security headers, and signing in.

Then open `https://iq.example.com` and sign in as `admin`.

## 2. Add people

Everyone who signs in is in `UI_AUTH_USERS_JSON` in `.env`: a username, a password and a role.

| Role | Can |
|---|---|
| `admin` | everything, plus projects, connections and people |
| `editor` | make requests, answer questions, sign off |
| `viewer` | read |

```sh
UI_AUTH_USERS_JSON={"admin":{"password":"…","role":"admin"},"maria":{"password":"…","role":"editor"}}
```

Use letters, digits and `-_.!` in passwords: a `$` would be read as the start of a variable. Apply the change with `docker compose -f docker-compose.prod.yml up -d`. A changed password or role signs that person out. In the app, **Business profile** then maps each person to a department, which decides who is asked and who signs.

If your company already has a sign-in service, `CUSTOM_AUTH` can use its session instead: see [PRD 06 §5](prd/06-architecture.md).

## 3. Connect your systems

[docs/connectors.md](connectors.md) has the steps for each one. Databases and Azure DevOps (with a token) need no setup here. A database on a private network must be allowed first: put its range in `IQ_DB_ALLOWED_NETWORKS`.

## Keep it healthy

**Back up the database.** It holds everything people did: requests, decisions, contracts and connections. The code index isn't in it, and doesn't need to be: the next sync rebuilds it.

```sh
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U inceptiq -d inceptiq --format=custom > ~/inceptiq-backups/inceptiq-$(date +%F).dump
```

Make the folder first, readable by you alone: `mkdir -m 700 ~/inceptiq-backups`. Run the backup every day from cron, copy the file to another machine, and **treat it as a secret**: connections' access tokens are in it. To restore into an empty install:

```sh
docker compose -f docker-compose.prod.yml stop api worker
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_restore -U inceptiq -d inceptiq --clean --if-exists < ~/inceptiq-backups/inceptiq-2027-01-15.dump
docker compose -f docker-compose.prod.yml up -d
```

**Update:** back up first. Migrations run on their own before the new version starts.

```sh
git pull
docker compose -f docker-compose.prod.yml up -d --build --wait
```

**See what's happening:**

```sh
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api worker
```

Logs are JSON lines, kept to 50 MB a service. [PRD 16](prd/16-logging-and-debugging.md) explains the fields.

## Settings worth knowing

[`.env.example`](../.env.example) describes every setting.

- **Models.** `IQ_MODELS` picks a file in `config/`: unset for Anthropic and Gemini, `gemini` for Gemini alone, `vertex` for Google Cloud.
- **The code index in a bucket.** It's kept on the server by default. To keep it in Google Cloud Storage, set `IQ_INDEX_BUCKET` to your bucket, `IQ_INDEX_BUNDLED_STORE=false`, `STORAGE_EMULATOR_HOST=` (empty), `GOOGLE_CLOUD_PROJECT` to the bucket's project, and `IQ_GCLOUD_DIR` to a folder with Google Cloud credentials.
- **Google Cloud credentials.** The app runs as user 10001, which must be able to read the folder in `IQ_GCLOUD_DIR`. Give it a copy of its own: `sudo cp -r ~/.config/gcloud /opt/iq-gcloud && sudo chown -R 10001 /opt/iq-gcloud`.
- **Behind your own proxy on the same server.** Keep `IQ_DOMAIN` as the address people type, and add the lines below. Your proxy then handles HTTPS and forwards to `http://127.0.0.1:8080`, which nobody outside the server can reach.

  ```sh
  IQ_SITE_ADDRESS=:80
  IQ_HTTP_PORT=127.0.0.1:8080
  IQ_HTTPS_PORT=127.0.0.1:8443
  ```

- **The network inside Docker** is `192.168.213.0/24`. If your own network uses that range, set `IQ_DOCKER_SUBNET` to a free one.
- **To see where time and money go,** send traces to an OpenTelemetry backend you run or trust: set `OTEL_EXPORTER_OTLP_ENDPOINT` in `.env`, and `OTEL_EXPORTER_OTLP_HEADERS` for its key. They hold names, IDs, counts and timings, never a prompt or a reply.

## Before you rely on it

- **It's pre-1.0.** Before you update, look for steps to take: `git fetch && git log ..origin/main --grep='Deploy notes'`.
- **One server is one point of failure.** There's no failover, so the backup is your way back.
- **Sign-in attempts aren't limited.** Keep the long random passwords, or put the site behind a VPN or your own sign-in.
- **Access tokens for connected systems aren't encrypted in the database.** Use an encrypted disk, limit who can reach the server, and connect with read-only accounts.
- **Your model provider receives parts of what you connect.** Check that your agreement with them allows it.
  - Sent: requests and answers, ticket text, the code and formulas a request touches, and table and column names with their short lists of codes, such as statuses. Marking a column as personal data keeps its codes back.
  - Never sent: database rows, sample rows and passwords. A simulation's rows go to the sandbox on your server, and stay in your database as the contract's evidence.
