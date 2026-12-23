# Connect your systems

INCEPTIQ reads the systems a change would land in, and never writes to them. An admin connects them per project: **Integrations → Connect**, then choose what's in scope.

| System | What it reads | What it needs first |
|---|---|---|
| **Databases:** Postgres, MySQL or MariaDB, SQLite, BigQuery | tables and columns; rows only when a change is simulated | nothing here; a read-only user in the database |
| **Azure DevOps Repos** | the code in the repos you choose | nothing, with a personal access token; an Entra app for "Sign in with Microsoft" |
| **GitHub** | the code in the repos you choose | a GitHub App |
| **Jira** | issues in the projects you choose, which can become requests | an Atlassian OAuth app |
| **Anaplan** | modules, line items and formulas; cells only when a change is simulated | an Anaplan OAuth client |

The systems a deployment offers are listed in `IQ_PLUGINS_ENABLED` in `.env`. The app won't start while one of them is missing its settings, so add a system together with its values, then restart: `docker compose up -d` (on a server, with `-f docker-compose.prod.yml`).

**Your address.** Below, `<address>` is `IQ_PUBLIC_URL`: `http://localhost:3000` on your own machine, or `https://` and your domain on a server.

## A database

Create a user that can only read, then enter its details in the app. The connect form offers a script for each database, and a user that can write is refused.

A database on a private network must be allowed first, so nobody can point INCEPTIQ at something internal. List its network in `IQ_DB_ALLOWED_NETWORKS`, such as `10.20.0.0/16`. Databases on public addresses need no entry.

## Azure DevOps Repos

**With a token.** In Azure DevOps, make a [personal access token](https://learn.microsoft.com/azure/devops/organizations/accounts/use-personal-access-tokens-to-authenticate) with **Code (Read)** and nothing else, and paste it in the app with your organization's name.

**With "Sign in with Microsoft".** Register an app in Microsoft Entra:
1. Accounts in any organizational directory, or your own tenant only.
2. A **Web** redirect URI: `<address>/api/integrations/azure_devops/callback`.
3. Delegated Azure DevOps permissions: `vso.code` and `vso.profile`.
4. A client secret.

```sh
IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID=
IQ_PLUGIN_AZURE_DEVOPS_CLIENT_SECRET=
# IQ_PLUGIN_AZURE_DEVOPS_SIGN_IN_TENANT=<your tenant's ID>   for your own tenant only
```

## GitHub

[Register a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app):
1. **Callback URL:** `<address>/api/integrations/github/callback`.
2. **Setup URL:** the same address, with **Redirect on update** ticked.
3. **Request user authorization (OAuth) during installation:** unticked. It switches the Setup URL off.
4. **Expire user authorization tokens:** left on.
5. **Webhook:** not active.
6. **Repository permissions:** Contents and Metadata, both read-only.
7. Generate a client secret. The slug is the last part of the app's public page address.

```sh
IQ_PLUGINS_ENABLED=["database","azure_devops","github"]
IQ_PLUGIN_GITHUB_APP_SLUG=
IQ_PLUGIN_GITHUB_CLIENT_ID=
IQ_PLUGIN_GITHUB_CLIENT_SECRET=
```

## Jira

In the [Atlassian developer console](https://developer.atlassian.com/console/myapps/), create an **OAuth 2.0 integration**:
1. **Permissions → Jira API:** `read:jira-work` and `read:jira-user`.
2. **Authorization → Callback URL:** `<address>/api/integrations/jira/callback`.

```sh
IQ_PLUGINS_ENABLED=["database","azure_devops","jira"]
IQ_PLUGIN_JIRA_CLIENT_ID=
IQ_PLUGIN_JIRA_CLIENT_SECRET=
```

## Anaplan

The two addresses below are your region's. A tenant administrator [creates an OAuth client](https://help.anaplan.com/create-an-oauth-20-client-0984a799-a667-4e70-8759-a134be32f48c) with the **authorization code** grant and the redirect address `<address>/api/integrations/anaplan/callback`. The person who connects must be a workspace administrator, because Anaplan shows a model's structure to nobody else.

```sh
IQ_PLUGINS_ENABLED=["database","azure_devops","anaplan"]
IQ_PLUGIN_ANAPLAN_APP_URL=https://us1a.app.anaplan.com
IQ_PLUGIN_ANAPLAN_API_URL=https://api.anaplan.com
IQ_PLUGIN_ANAPLAN_CLIENT_ID=
IQ_PLUGIN_ANAPLAN_CLIENT_SECRET=
```

## A system that isn't here

A connector is a small Python package on the plugin SDK (`core/integrations/sdk`), and only that package knows the vendor's name. [ADR 0001](adr/0001-plugin-sdk-and-registry.md) describes the interface, `plugins/jira` is a good one to copy, and `make test-contract` checks yours against the rules every connector keeps.
