// Synthetic data for a code connection made with a pasted token (ADR 0019 §11): a Kestrel
// organization's repos by project, shaped as lib/api/schema.d.ts declares them. Shared by the Vitest
// suites and the Playwright spec.
import { CONNECTION, JIRA_INTEGRATION, type S } from "./fixtures";

export const AZ_INTEGRATION: S["Integration"] = {
  manifest: {
    ...JIRA_INTEGRATION.manifest,
    id: "azure_devops",
    name: "Azure DevOps",
    category: "code",
    auth: "oauth2",
    fallback_auth: "api_key",
    capabilities: ["export_config"],
    scopes: { required: ["vso.code", "vso.profile"], optional: [] },
  },
  enabled: true,
  sign_in: true,
};

const ORG = "kestrel-co";
const repo = (project: string, name: string): S["Resource"] => ({
  ref: `${ORG}/${project}/${name}`,
  name,
  attrs: { project_name: `${ORG} / ${project}`, repo: name, default_branch: "main" },
});

const AZ_REPOS = [
  repo("Comp Platform", "comp-sync"),
  repo("Comp Platform", "payout-engine"),
  repo("Finance Ops", "ledger-export"),
];

const SET_AT = new Date(Date.now() - 2 * 86_400_000).toISOString();

const AZ_CREDENTIALS: S["CredentialsOut"] = {
  config: { organization: ORG },
  ca_set: false,
  server_version: null,
  warnings: [],
  secrets_set: { by: "sofia.lindqvist", at: SET_AT },
  file: null,
  health_code: null,
  privileges: [],
};

/** Just connected by a token: the test passed, nothing is picked yet. */
export const AZ_FRESH: S["ConnectionOut"] = {
  ...CONNECTION,
  id: "con_az",
  plugin_id: "azure_devops",
  plugin_version: "0.1.0",
  account: "Sofia Lindqvist",
  tenant: ORG,
  scopes: [],
  manage_url: null,
  resources: AZ_REPOS,
  scope: { all: false, resources: [] },
  enabled: false,
  sync: {},
  via: "credentials",
  credentials: AZ_CREDENTIALS,
};

/** Two repos in use, read this morning. */
export const AZ_ON: S["ConnectionOut"] = {
  ...AZ_FRESH,
  enabled: true,
  scope: { all: false, resources: [AZ_REPOS[0]?.ref ?? "", AZ_REPOS[1]?.ref ?? ""] },
  sync: {
    resources: Object.fromEntries(
      AZ_REPOS.slice(0, 2).map((r) => [r.ref, { status: "ok", finished_at: SET_AT }]),
    ),
  },
};

/** The token was refused at the last check: expired or revoked. */
export const AZ_REFUSED: S["ConnectionOut"] = {
  ...AZ_ON,
  health: "failed",
  health_detail: "the system refused our credentials",
  credentials: { ...AZ_CREDENTIALS, health_code: "auth_refused" },
};

/** The token wasn't refused, but Azure DevOps didn't answer the last check. */
export const AZ_UNANSWERED: S["ConnectionOut"] = {
  ...AZ_REFUSED,
  health_detail: "the system answered with an error",
  credentials: { ...AZ_CREDENTIALS, health_code: "unreachable" },
};

/** Connected by Microsoft sign-in, and the vendor stopped answering for it. */
export const AZ_SIGN_IN_FAILED: S["ConnectionOut"] = {
  ...AZ_ON,
  health: "failed",
  health_detail: "the system answered with an error",
  scopes: ["vso.code", "vso.profile"],
  via: "sign_in",
  credentials: null,
};
