// The database connect screens (ADR 0013 §9, the approved database-connect design):
// the store tile, the credentials form with every refusal, the SQLite file, the
// table picker with its preview and marks, Connected, and the connection page for admins and a
// viewer. Each state is checked with axe at 0 violations at 1440, 880 and 390, and for overflow on the
// phone; then the flows: the engine, a refusal, edit, marks, read again and roles. The API is served
// from synthetic fixtures (PRD 12 §9). SHOTS_DIR saves a screenshot of every state.
import { expect, test, type Page } from "@playwright/test";
import {
  DB_CREDENTIALS,
  DB_FRESH,
  DB_INTEGRATION,
  DB_ON,
  PICKED,
  TABLES,
  ref,
} from "../test/database-fixtures";
import { AS_EDITOR, CONNECTION, INTEGRATIONS, mockApi, type Api } from "./fixtures/app-screens";
import { noAxeViolations, runShots, type Shot } from "./fixtures/shots";

test.use({ timezoneId: "Europe/London", locale: "en-GB" });

const integrations = [...INTEGRATIONS, DB_INTEGRATION];
const DETAILS = "/integrations/?connect=database&step=signin";
const SCOPE = "/integrations/?connect=database&step=scope";
const DONE = "/integrations/?connect=database&step=done";
const PAGE = "/integrations/?connection=con_db";
const VIEWER = { user: "ola.nwosu", role: "viewer" } as const;

const credentials = (over: Partial<typeof DB_CREDENTIALS>) => ({ ...DB_CREDENTIALS, ...over });
const REQUIRE = {
  ...DB_ON,
  credentials: credentials({ config: { ...DB_CREDENTIALS.config, tls: "require" } }),
};
const POSTGRES = {
  ...DB_FRESH,
  tenant: "uat-pg.kestrel.example:5432/comp_uat",
  credentials: credentials({
    config: { ...DB_CREDENTIALS.config, engine: "postgres", port: 5432, database: "comp_uat" },
    server_version: "Postgres 14.12",
    warnings: ["create_on_schema"],
  }),
};
const SQLITE = {
  ...DB_FRESH,
  account: "file",
  tenant: "an uploaded file",
  resources: (DB_FRESH.resources ?? []).slice(0, 4).map((r) => ({
    ...r,
    ref: r.ref.replace("erp_demo.", "main."),
    attrs: { ...r.attrs, schema: "main" },
  })),
  credentials: credentials({
    config: { engine: "sqlite", tls: "verify" },
    server_version: "SQLite 3.46",
    secrets_set: null,
    file: {
      name: "kestrel-erp.sqlite",
      size: 4_404_019,
      uploaded_by: "sofia.lindqvist",
      uploaded_at: new Date().toISOString(),
    },
  }),
};
const read = DB_ON.sync.resources as Record<string, object>;
const SCHEMA = {
  ...DB_ON,
  sync: {
    resources: {
      ...read,
      [ref("tabSales Invoice")]: { ...read[ref("tabSales Invoice")], error_code: "schema_changed" },
      [ref("tabPayment Entry")]: {
        status: "failed",
        finished_at: "2026-11-15T11:04:00Z",
        error: "the read took too long and was stopped",
        error_code: "timeout",
      },
    },
  },
};
const CANT_READ = {
  ...DB_ON,
  health: "failed" as const,
  health_detail: "the database refused the connection",
  credentials: credentials({ health_code: "unreachable" }),
};
const WRITE = {
  ...DB_ON,
  health: "failed" as const,
  credentials: credentials({ health_code: "role_can_write", privileges: ["INSERT", "UPDATE"] }),
};

const api = (connections: Api["connections"], over: Partial<Api> = {}): Api => ({
  connections,
  integrations,
  tables: TABLES,
  ...over,
});

/** The credentials POST answers this refusal (422), or never answers (the test in progress). */
function refuse(body: object | "hang", status = 422) {
  return async (page: Page) => {
    await page.route("**/api/projects/*/connections/database/credentials", (route) =>
      body === "hang"
        ? new Promise<void>(() => undefined)
        : route.fulfill({
            status,
            json: { type: "credentials_refused", privileges: [], errors: [], ...body },
          }),
    );
  };
}

async function fill(page: Page, over: Record<string, string> = {}) {
  const values = {
    Host: "erp-uat.kestrel.example",
    Database: "erp_demo",
    User: "iq_reader",
    Password: "correct-horse",
    ...over,
  };
  await page.getByRole("radio", { name: "MySQL" }).click();
  for (const [label, value] of Object.entries(values)) {
    await page.getByLabel(label, { exact: true }).fill(value);
  }
}

async function fillBigQuery(page: Page) {
  await page.getByRole("radio", { name: "BigQuery" }).click();
  await page.getByLabel("GCP project").fill("kestrel-demo-project");
  await page.getByLabel("Dataset", { exact: true }).fill("iq_synthetic_erp");
  await page.getByLabel("Location").fill("US");
}

/** Fill, save, and see the refusal: the banner takes focus. */
function refusedWith(title: string, over: Record<string, string> = {}) {
  return async (page: Page) => {
    await fill(page, over);
    await page.getByRole("button", { name: "Test and save" }).click();
    await expect(page.getByText(title)).toBeVisible();
  };
}

const sqlite = async (page: Page) => {
  await page.getByRole("radio", { name: "SQLite" }).click();
};
const chooseFile = (size: number) => async (page: Page) => {
  await sqlite(page);
  await page.getByLabel("Database file").setInputFiles({
    name: "kestrel-erp.sqlite",
    mimeType: "application/vnd.sqlite3",
    buffer: Buffer.alloc(size),
  });
};

const DETAILS_READY = "Which database does";
const SHOTS: Shot[] = [
  {
    name: "tile",
    url: "/integrations/",
    api: { connections: [CONNECTION], integrations },
    ready: "GitHub, Azure DevOps, Anaplan, Jira and Database connect today.",
    act: async (page) => {
      const tile = page.getByRole("listitem").filter({ hasText: "A read-only database user" });
      await expect(tile.getByText("Ready to connect")).toBeVisible();
    },
  },
  { name: "details-empty", url: DETAILS, api: api([]), ready: DETAILS_READY },
  { name: "details-filled", url: DETAILS, api: api([]), ready: DETAILS_READY, act: (p) => fill(p) },
  {
    name: "details-bigquery",
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    act: fillBigQuery,
  },
  {
    name: "details-testing",
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    before: refuse("hang"),
    act: async (page) => {
      await fill(page);
      await page.getByRole("button", { name: "Test and save" }).click();
      await expect(page.getByText(/Connecting, signing in and checking/)).toBeVisible();
    },
  },
  ...(
    [
      [
        "err-write",
        { reason: "role_can_write", privileges: ["INSERT", "UPDATE", "DELETE"] },
        "This user can change data, so nothing was saved",
        { User: "erp_app" },
      ],
      ["err-auth", { reason: "auth_refused" }, "The database refused the user or password", {}],
      ["err-unreachable", { reason: "unreachable" }, "INCEPTIQ couldn't reach the database", {}],
      ["err-tls", { reason: "tls_failed" }, "The encrypted connection failed", {}],
      [
        "err-private",
        { reason: "address_refused", code: "private" },
        "This host is on a private network",
        { Host: "erp-uat.kestrel.internal" },
      ],
      [
        "err-internal",
        { reason: "address_refused", code: "loopback" },
        "INCEPTIQ won't connect to this address",
        { Host: "127.0.0.1" },
      ],
      [
        "err-tls-off",
        { reason: "address_refused", code: "tls_off" },
        "Off is only for allow-listed networks",
        {},
      ],
      [
        "err-port",
        { reason: "invalid_field", errors: [{ field: "port", message: "x" }] },
        "Enter a port from 1 to 65535.",
        {},
      ],
    ] as const
  ).map(([name, body, title, over]): Shot => ({
    name,
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    before: refuse(body),
    act: refusedWith(title, over),
  })),
  { name: "sqlite-empty", url: DETAILS, api: api([]), ready: DETAILS_READY, act: sqlite },
  {
    name: "sqlite-chosen",
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    act: chooseFile(4_404_019),
  },
  {
    name: "sqlite-wal",
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    before: refuse({ reason: "bad_file", code: "wal" }),
    act: async (page) => {
      await chooseFile(1024)(page);
      await page.getByRole("button", { name: "Test and save" }).click();
      await expect(page.getByText(/This file is in WAL mode/)).toBeVisible();
      await expect(page.locator("#db-file-error")).toBeFocused();
    },
  },
  {
    name: "sqlite-big",
    url: DETAILS,
    api: api([]),
    ready: DETAILS_READY,
    act: async (page) => {
      await chooseFile(21 * 1024 * 1024)(page);
      await page.getByRole("button", { name: "Test and save" }).click();
      await expect(page.getByText(/the limit is 20 MB/)).toBeVisible();
      await expect(page.locator("#db-file-error")).toBeFocused();
    },
  },
  {
    name: "scope-first",
    url: SCOPE,
    api: api([DB_FRESH], { tables: [] }),
    ready: "Which tables does",
  },
  {
    name: "scope-review",
    url: SCOPE,
    api: api([DB_ON]),
    ready: "Which tables does",
    act: async (page) => {
      await page.getByRole("button", { name: "Columns of tabSales Invoice" }).click();
      await expect(
        page.getByRole("region", { name: "Sample rows of tabSales Invoice" }),
      ).toBeVisible();
    },
  },
  {
    name: "scope-require",
    url: SCOPE,
    api: api([{ ...REQUIRE, enabled: false, scope: { all: false, resources: [] } }], {
      tables: [],
    }),
    ready: "Encrypted, not verified.",
  },
  {
    name: "scope-pg",
    url: SCOPE,
    api: api([POSTGRES], { tables: [] }),
    ready: "Reads only, with one exception:",
  },
  { name: "scope-sqlite", url: SCOPE, api: api([SQLITE], { tables: [] }), ready: "Wrong file?" },
  { name: "done", url: DONE, api: api([DB_ON]), ready: "Check the marks" },
  { name: "page-healthy", url: PAGE, api: api([DB_ON]), ready: "Connection details" },
  { name: "page-require", url: PAGE, api: api([REQUIRE]), ready: "Encrypted, not verified." },
  {
    name: "page-edit",
    url: PAGE,
    api: api([DB_ON]),
    ready: "Connection details",
    act: async (page) => {
      await page.getByRole("button", { name: "Change details" }).click();
      await expect(page.getByPlaceholder("Leave blank to keep the stored password")).toBeVisible();
    },
  },
  { name: "page-schema", url: PAGE, api: api([SCHEMA]), ready: "2 of 5 tables need reading again" },
  {
    name: "page-cant-read",
    url: PAGE,
    api: api([CANT_READ]),
    ready: "INCEPTIQ can't read the database",
  },
  {
    name: "page-write",
    url: PAGE,
    api: api([WRITE]),
    ready: "The database user can now change data",
  },
  {
    name: "page-viewer",
    url: PAGE,
    api: api([AS_EDITOR(DB_ON)], { status: VIEWER }),
    ready: "You can see this connection; only admins change it.",
  },
];

runShots(SHOTS);

test("switching the engine moves the port, and SQLite swaps the server for a file", async ({
  page,
}) => {
  await mockApi(page, api([]));
  await page.goto(DETAILS);
  const port = page.getByLabel("Port", { exact: true });
  await expect(port).toHaveValue("5432");
  await page.getByRole("radio", { name: "MySQL" }).click();
  await expect(port).toHaveValue("3306");
  await port.fill("3308");
  await page.getByRole("radio", { name: "Postgres" }).click();
  await expect(port).toHaveValue("3308");
  await page.getByRole("radio", { name: "SQLite" }).click();
  await expect(page.getByLabel("Host", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Database file")).toBeAttached();
  await expect(page.getByText("Encryption (TLS)")).toHaveCount(0);
});

test("a user that can write is refused: every field stays, focus is on why, with the script", async ({
  page,
}) => {
  await mockApi(page, api([]));
  await refuse({ reason: "role_can_write", privileges: ["INSERT", "UPDATE"] })(page);
  await page.goto(DETAILS);
  await fill(page, { User: "erp_app" });
  await page.getByRole("button", { name: "Test and save" }).click();
  const banner = page.locator("#db-refusal");
  await expect(banner).toBeFocused();
  await expect(banner.getByRole("list", { name: "Privileges found" })).toContainText("INSERT");
  await expect(banner.locator("pre")).toContainText("GRANT SELECT, SHOW VIEW ON `erp_demo`.*");
  await expect(page.getByLabel("User", { exact: true })).toHaveValue("erp_app");
  await expect(page.getByLabel("User", { exact: true })).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByLabel("Password", { exact: true })).toHaveValue("correct-horse");
  await noAxeViolations(page);
});

test("editing with a blank password keeps it; a new host needs it again", async ({ page }) => {
  await mockApi(page, api([DB_ON]));
  const sent: string[] = [];
  await page.route("**/api/projects/*/connections/database/credentials", async (route) => {
    sent.push(route.request().postData() ?? "");
    await route.fulfill({ json: DB_ON });
  });
  await page.goto(PAGE);
  await page.getByRole("button", { name: "Change details" }).click();
  await page.getByLabel("Host", { exact: true }).fill("erp-uat2.kestrel.example");
  await page.getByRole("button", { name: "Test and save" }).click();
  await expect(
    page.getByText("Type the password again: it isn't sent to a new host.").first(),
  ).toBeVisible();
  await expect(page.getByLabel("Password", { exact: true })).toBeFocused();
  expect(sent).toHaveLength(0);
  await page.getByLabel("Host", { exact: true }).fill("erp-uat.kestrel.example");
  await page.getByRole("button", { name: "Test and save" }).click();
  await expect(
    page.getByText("Saved. The connection was tested and still reads only."),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Connection details" })).toBeFocused();
  expect(sent).toHaveLength(1);
  expect(sent[0]).toContain('"host":"erp-uat.kestrel.example"');
  expect(sent[0]).not.toContain("secrets");
});

test("a changed mark shows in the footer and is saved with the tables", async ({ page }) => {
  await mockApi(page, api([DB_ON]));
  let body: { scope: { marks: object[]; resources: string[] } } | null = null;
  await page.route("**/api/projects/*/connections/con_db", async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    body = route.request().postDataJSON() as typeof body;
    await route.fulfill({ json: DB_ON });
  });
  await page.goto(SCOPE);
  await page.getByRole("button", { name: "Columns of tabSales Person" }).click();
  await page.getByRole("checkbox", { name: "Personal data: sales_person_name" }).check();
  await expect(page.getByText("Changed by you")).toBeVisible();
  await expect(page.getByText(/1 mark changed · saving reads tabSales Person again/)).toBeVisible();
  await page.getByRole("button", { name: "Use 5 tables" }).click();
  await expect.poll(() => body).not.toBeNull();
  expect(body).toMatchObject({
    scope: {
      resources: PICKED,
      marks: [{ table: ref("tabSales Person"), column: "sales_person_name", sensitive: true }],
    },
  });
});

test("Read them again queues the tables that need it", async ({ page }) => {
  await mockApi(page, api([SCHEMA]));
  let refs: string[] = [];
  await page.route("**/api/projects/*/connections/con_db/sync", async (route) => {
    refs = (route.request().postDataJSON() as { refs: string[] }).refs;
    await route.fulfill({ status: 202, json: { queued: refs, already: [] } });
  });
  await page.goto(PAGE);
  await page.getByRole("button", { name: "Read them again" }).click();
  await expect.poll(() => refs.sort()).toEqual([ref("tabPayment Entry"), ref("tabSales Invoice")]);
});

test("a viewer sees each table's status, and no details card or Change tables", async ({
  page,
}) => {
  await mockApi(page, api([AS_EDITOR(DB_ON)], { status: VIEWER }));
  await page.goto(PAGE);
  await expect(page.getByText("tabSales Invoice")).toBeVisible();
  await expect(page.getByText("Up to date").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Connection details" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Change tables" })).toHaveCount(0);
});
