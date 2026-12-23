// Synthetic API data for tests (the approved mock's Kestrel Components), shaped as
// lib/api/schema.d.ts declares it. Shared by the Vitest suites (through MSW) and the Playwright specs.
import type { Org, Person } from "../features/profile/api";
import type { components } from "../lib/api/schema";

export type S = components["schemas"];

const person = (
  login: string,
  display_name: string,
  rest: Pick<Person, "app_role" | "last_seen_at">,
): Person => ({ id: `per_${login}`, login, display_name, identities: {}, ...rest });

export const ORG: Org = {
  id: "org_kestrel",
  slug: "kestrel-components",
  name: "Kestrel Components",
  has_logo: false,
};

export const PEOPLE: Person[] = [
  person("sofia.lindqvist", "Sofia Lindqvist", {
    app_role: "admin",
    last_seen_at: "2026-11-12T09:30:00Z",
  }),
  person("lena.brandt", "Lena Brandt", {
    app_role: "editor",
    last_seen_at: "2026-11-11T16:02:00Z",
  }),
  person("tomas.ferreira", "Tomás Ferreira", {
    app_role: "editor",
    last_seen_at: "2026-11-11T15:20:00Z",
  }),
  person("marcus.delaney", "Marcus Delaney", {
    app_role: "viewer",
    last_seen_at: null,
  }),
  person("aisha.karim", "Aisha Karim", {
    app_role: "editor",
    last_seen_at: "2026-11-11T11:47:00Z",
  }),
  person("joel.mensah", "Joel Mensah", {
    app_role: "editor",
    last_seen_at: "2026-11-10T10:05:00Z",
  }),
  person("kenji.watanabe", "Kenji Watanabe", {
    app_role: "editor",
    last_seen_at: "2026-11-12T08:15:00Z",
  }),
  person("ola.nwosu", "Ola Nwosu", {
    app_role: "viewer",
    last_seen_at: "2026-11-09T14:00:00Z",
  }),
  person("helen.strand", "Helen Strand", {
    app_role: "viewer",
    last_seen_at: "2026-11-10T09:12:00Z",
  }),
];

/** The org's departments (ADR 0014 §1). */
export const DEPARTMENTS: S["DepartmentOut"][] = [
  "Sales",
  "Compensation",
  "Finance",
  "Sales Operations",
  "HR & Legal",
  "Engineering",
  "IT",
].map((name) => ({ id: `dep_${name.toLowerCase().replace(/\W+/g, "_")}`, name }));

const dep = (name: string) => {
  const found = DEPARTMENTS.find((d) => d.name === name);
  if (!found) throw new Error(name);
  return found;
};

const member = (
  login: string,
  departments: [string, boolean][],
  over: Partial<S["BusinessUserOut"]> = {},
): S["BusinessUserOut"] => {
  const p = PEOPLE.find((x) => x.login === login);
  return {
    id: `bu_${login}`,
    person: { id: p?.id ?? `per_${login}`, display_name: p?.display_name ?? login },
    login,
    app_role: p?.app_role ?? null,
    last_seen_at: p?.last_seen_at ?? null,
    departments: departments.map(([name, signs_off]) => ({ department: dep(name), signs_off })),
    ...over,
  };
};

/** comp-fy27's business users (the approved design's table): HR & Legal has nobody who signs off,
 * and one person was added by email and hasn't signed in. */
export const BUSINESS_USERS: S["BusinessUserOut"][] = [
  member("sofia.lindqvist", [["Sales", true]]),
  member("aisha.karim", [["Sales Operations", true]]),
  member("joel.mensah", [["HR & Legal", false]]),
  member("kenji.watanabe@kestrel.example", [["Engineering", true]], {
    person: { id: "per_kenji_email", display_name: "kenji.watanabe@kestrel.example" },
  }),
  member("lena.brandt", [["Compensation", true]]),
  member("marcus.delaney", [["Finance", false]]),
  member("tomas.ferreira", [
    ["Compensation", false],
    ["Finance", true],
  ]),
];

export const PROJECTS: S["Project"][] = [
  {
    id: "prj_comp",
    slug: "comp-fy27",
    name: "Commission FY27",
    owner: { id: "per_sofia", login: "sofia.lindqvist", display_name: "Sofia Lindqvist" },
  },
];

const manifest = (
  id: string,
  name: string,
  rest: Pick<S["Manifest"], "category" | "capabilities" | "scopes">,
): S["Manifest"] => ({
  id,
  name,
  version: "1.0.0",
  publisher: "INCEPTIQ",
  description: `${name}, read-only.`,
  icon: "code",
  homepage: "https://example.com",
  auth: "oauth2",
  config_schema: {},
  freshness: "per_cr",
  data_classes: ["pii"],
  min_core_version: "0.1.0",
  ...rest,
});

export const INTEGRATIONS: S["Integration"][] = [
  {
    manifest: manifest("github", "GitHub", {
      category: "code",
      capabilities: ["export_config"],
      scopes: { required: ["contents:read", "metadata:read"], optional: [] },
    }),
    enabled: true,
    sign_in: true,
  },
  {
    manifest: manifest("anaplan", "Anaplan", {
      category: "planning",
      capabilities: ["export_config"],
      scopes: { required: ["openid", "profile", "email", "offline_access"], optional: [] },
    }),
    enabled: true,
    sign_in: true,
  },
];

const repo = (name: string, language: string): S["Resource"] => ({
  ref: `kestrel-co/${name}`,
  name,
  attrs: { default_branch: "develop", language, visibility: "private" },
});

/** comp-fy27's GitHub connection, as an admin sees it: Sofia signed in as sofia-kestrel. */
export const CONNECTION: S["ConnectionOut"] = {
  id: "con_github",
  project_id: "prj_comp",
  plugin_id: "github",
  plugin_version: "1.0.0",
  account: "sofia-kestrel",
  scopes: ["contents:read", "metadata:read"],
  manage_url: "https://github.com/apps/inceptiq-dev/installations/new",
  health: "ok",
  health_detail: "",
  checked_at: "2026-11-13T10:55:02Z",
  resources: [repo("comp-sync", "Python"), repo("erpnext", "Python"), repo("hrms", "Python")],
  resources_at: "2026-11-13T10:55:02Z",
  created_by: "sofia.lindqvist",
  created_at: "2026-11-12T09:40:00Z",
  /** The accounts the app is installed on, as the GitHub plugin sends them. */
  tenant: "kestrel-co",
  reconnect_request: null,
  scope: { all: false, resources: ["kestrel-co/comp-sync", "kestrel-co/erpnext"] },
  enabled: true,
  sync: {
    resources: {
      "kestrel-co/comp-sync": { status: "ok", finished_at: "2026-11-13T10:52:44Z" },
      "kestrel-co/erpnext": { status: "ok", finished_at: "2026-11-13T10:41:10Z" },
    },
  },
  missing: [],
  via: "sign_in",
};

/** Just back from GitHub: stored, nothing picked yet, not on. */
export const FRESH: S["ConnectionOut"] = {
  ...CONNECTION,
  scope: { all: false, resources: [] },
  enabled: false,
  sync: {},
};

/** The sign-in ended and couldn't refresh (ADR 0003 §3). */
export const ENDED: S["ConnectionOut"] = {
  ...CONNECTION,
  health: "needs_reconnect",
  checked_at: "2026-11-13T08:12:00Z",
};

const SHOWN = ["site_url", "site_name", "project_name", "schema", "view"];

/** What a non-admin is sent: no account or tenant, and of the grant only the in-scope resources,
 * with where they live and their names (null until the grant is read). */
export const AS_EDITOR = (c: S["ConnectionOut"]): S["ConnectionOut"] => ({
  ...c,
  account: null,
  tenant: null,
  credentials: null,
  resources:
    c.resources
      ?.filter((r) => c.scope.all || (c.scope.resources ?? []).includes(r.ref))
      .map((r) => ({
        ...r,
        attrs: Object.fromEntries(Object.entries(r.attrs ?? {}).filter(([k]) => SHOWN.includes(k))),
      })) ?? null,
});

const model = (workspace: string, name: string, active = true): S["Resource"] => ({
  ref: `${workspace.replace(/\W/g, "")}/${name.replace(/\W/g, "")}`,
  name: `${workspace} / ${name}`,
  attrs: {
    workspace_name: workspace,
    model_name: name,
    active_state: active ? "ACTIVE" : "ARCHIVED",
  },
});

/** comp-fy27's Anaplan sign-in, just back: Sofia's account, models in two workspaces. */
export const ANAPLAN: S["ConnectionOut"] = {
  ...FRESH,
  id: "con_anaplan",
  plugin_id: "anaplan",
  account: "sofia.lindqvist@kestrel.example",
  tenant: "Kestrel Components",
  scopes: ["email", "offline_access", "openid", "profile"],
  manage_url: null,
  resources: [
    model("Kestrel Planning", "Comp Plan"),
    model("Kestrel Sandbox", "Comp Plan (sandbox)"),
    model("Kestrel Sandbox", "Forecast (sandbox)"),
    model("Kestrel Planning", "Opex", false),
  ],
};

export const JIRA_INTEGRATION: S["Integration"] = {
  manifest: manifest("jira", "Jira", {
    category: "tickets",
    capabilities: ["export_transactions"],
    scopes: { required: ["read:jira-work", "offline_access"], optional: [] },
  }),
  enabled: true,
  sign_in: true,
};

const SITE = "https://kestrel.atlassian.net";
const SANDBOX = "https://kestrel-sandbox.atlassian.net";
const project = (site: string, key: string, name: string): S["Resource"] => ({
  ref: `${site === SITE ? "c1d2" : "s9t8"}/${key}`,
  name: `${key} · ${name}`,
  attrs: { site_name: site.slice(8, site.indexOf(".")), site_url: site, project_name: name },
});
export const REQ = "c1d2/REQ";
export const DISP = "c1d2/DISP";
export const JIRA_FILTER = "labels = inceptiq AND statusCategory != Done";

/** comp-fy27's Jira connection, as an admin sees it: projects REQ and DISP on Kestrel's site, read
 * moments ago, with a filter saved at 10:41 that matched 12 issues. */
export const JIRA: S["ConnectionOut"] = {
  ...CONNECTION,
  id: "con_jira",
  plugin_id: "jira",
  account: "Sofia Lindqvist",
  tenant: SITE,
  scopes: ["offline_access", "read:jira-work"],
  manage_url: "https://id.atlassian.com/manage-profile/apps",
  checked_at: "2026-11-15T11:02:00Z",
  created_at: "2026-11-15T10:40:00Z",
  resources: [
    project(SITE, "REQ", "Change requests"),
    project(SITE, "DISP", "Disputes"),
    project(SITE, "WEB", "Website"),
  ],
  scope: {
    all: false,
    resources: [REQ, DISP],
    intake: {
      filter: JIRA_FILTER,
      since: "2026-11-15T10:41:00Z",
      matches: 12,
      saved_by: "sofia.lindqvist",
    },
  },
  sync: {
    resources: {
      [REQ]: { status: "ok", finished_at: "2026-11-15T11:02:10Z", issues: 142, components: 3 },
      [DISP]: { status: "ok", finished_at: "2026-11-15T11:02:10Z", issues: 38, components: 1 },
    },
  },
};

/** The same sign-in reaching a second site, whose sandbox also has a REQ project. */
export const JIRA_TWO_SITES: S["ConnectionOut"] = {
  ...JIRA,
  tenant: `${SITE}, ${SANDBOX}`,
  resources: [
    ...(JIRA.resources ?? []),
    project(SANDBOX, "REQ", "Change requests (sandbox)"),
    project(SANDBOX, "OPS", "Ops tickets"),
  ],
};

/** Two issues match the filter, but their reporters are linked to nobody in comp-fy27. */
export const HELD: S["HeldIssue"][] = [
  {
    resource: REQ,
    key: "REQ-9",
    summary: "CR-1043: From Q2, the accelerator above 120% of quota rises to 2×.",
    url: `${SITE}/browse/REQ-9`,
    reporter_name: "Lena B.",
    reporter_account: "5f1a-lena",
    reason: "unmapped_reporter",
    held_since: "2026-11-15T10:48:00Z",
  },
  {
    resource: DISP,
    key: "DISP-3",
    summary: "DISP-311: Why am I $6,000 short?",
    url: `${SITE}/browse/DISP-3`,
    reporter_name: "Dev Malhotra",
    reporter_account: "5f1a-dev",
    reason: "unmapped_reporter",
    held_since: "2026-11-15T10:52:00Z",
  },
];

/** What a test changes from the default, signed-in-admin-with-GitHub world. */
export interface Api {
  status?: Partial<S["StatusOut"]>;
  org?: Org | null;
  people?: Person[];
  projects?: S["Project"][];
  departments?: S["DepartmentOut"][];
  /** The current project's business users, or "fail" for a 503. */
  businessUsers?: S["BusinessUserOut"][] | "fail";
  integrations?: S["Integration"][] | "fail";
  /** The current project's connections. */
  connections?: S["ConnectionOut"][];
  /** Answer PUT /api/org with this status, to show a failed save. */
  orgPut?: number;
  /** A tickets connection's issues waiting for an owner. */
  held?: S["HeldIssue"][];
  /** A database connection's tables as last read (GET …/tables). */
  tables?: S["TableOut"][];
  /** The inbox (GET /api/inbox, filtered by `project_id` as the API does); empty by default. */
  inbox?: S["InboxItem"][];
  /** Follow-up notices (GET /api/notices, filtered by `project_id`); empty by default. */
  notices?: S["NoticeItem"][];
  /** The tickets Attach offers (GET …/tickets, test/cr-tickets-api.ts); by default the project has
   * no ticket system connected, so Attach stays text only. "forbidden" is a viewer's 403. */
  tickets?: Partial<S["TicketsOut"]> | "forbidden";
}

/** The /api/auth/status answer for an `Api`. */
export function statusFor(api: Api) {
  return {
    enabled: true,
    mode: "builtin",
    authenticated: true,
    user: "sofia.lindqvist",
    role: "admin",
    ...api.status,
  };
}

/** A CR's ADR 0015 lineage at rest: no parent, no follow-ups, Change this not offered. */
export const NO_LINEAGE = {
  follows: null,
  followed_by: [],
  can_change: false,
  change_prefill: null,
  replaced: null,
  overlaps: 0,
  stale_baselines: [],
} satisfies Partial<S["CrOut"]>;
