// Synthetic data for the database connect screens (ADR 0013 §9),
// shaped as lib/api/schema.d.ts declares it. Shared by the Vitest suites
// and the Playwright spec. Rows are as read: no masking.
import { CONNECTION, JIRA_INTEGRATION, type S } from "./fixtures";

export const DB_INTEGRATION: S["Integration"] = {
  manifest: {
    ...JIRA_INTEGRATION.manifest,
    id: "database",
    name: "Database",
    category: "database",
    auth: "db_credentials",
    capabilities: ["export_config"],
    scopes: { required: ["SELECT"], optional: [] },
  },
  enabled: true,
  sign_in: true,
};

const SCHEMA = "erp_demo";
const table = (name: string, rows: number | null, view = false): S["Resource"] => ({
  ref: `${SCHEMA}.${name}`,
  name,
  attrs: { schema: SCHEMA, view, rows_estimate: rows },
});
export const ref = (name: string) => `${SCHEMA}.${name}`;

const TABLE_RESOURCES: S["Resource"][] = [
  table("tabCommission Payout Line", 1000),
  table("tabCustomer", 2000),
  table("tabItem", 64),
  table("tabPayment Entry", 2870),
  table("tabSales Invoice", 3240),
  table("tabSales Person", 132),
  table("tabSales Team", 3240),
  table("vw_payout_by_quarter", null, true),
];
export const PICKED = [
  "tabCustomer",
  "tabPayment Entry",
  "tabSales Invoice",
  "tabSales Person",
  "tabSales Team",
].map(ref);

export const DB_CREDENTIALS: S["CredentialsOut"] = {
  config: {
    engine: "mysql",
    host: "erp-uat.kestrel.example",
    port: 3306,
    database: "erp_demo",
    user: "iq_reader",
    tls: "verify",
  },
  ca_set: false,
  server_version: "MariaDB 11.4",
  warnings: [],
  secrets_set: { by: "sofia.lindqvist", at: "2026-11-15T10:40:00Z" },
  file: null,
  health_code: null,
  privileges: [],
};

/** Just connected: the test passed, nothing is picked yet. */
export const DB_FRESH: S["ConnectionOut"] = {
  ...CONNECTION,
  id: "con_db",
  plugin_id: "database",
  plugin_version: "0.1.0.dev1",
  account: "iq_reader",
  tenant: "erp-uat.kestrel.example:3306/erp_demo",
  scopes: [],
  manage_url: null,
  resources: TABLE_RESOURCES,
  scope: { all: false, resources: [] },
  enabled: false,
  sync: {},
  via: "credentials",
  credentials: DB_CREDENTIALS,
};

const READ_AT = "2026-11-15T10:41:00Z";
const COLUMNS: Record<string, number> = {
  tabCustomer: 10,
  "tabPayment Entry": 28,
  "tabSales Invoice": 14,
  "tabSales Person": 7,
  "tabSales Team": 8,
};

/** Five tables read at 10:41. */
export const DB_ON: S["ConnectionOut"] = {
  ...DB_FRESH,
  enabled: true,
  checked_at: "2026-11-15T11:02:00Z",
  scope: { all: false, resources: PICKED, marks: [] },
  sync: {
    resources: Object.fromEntries(
      PICKED.map((r) => {
        const name = r.slice(SCHEMA.length + 1);
        const rows = TABLE_RESOURCES.find((t) => t.ref === r)?.attrs?.rows_estimate ?? null;
        return [
          r,
          {
            status: "ok",
            finished_at: READ_AT,
            synced_at: READ_AT,
            columns: COLUMNS[name] ?? 0,
            rows_estimate: rows,
            error_code: null,
          },
        ];
      }),
    ),
  },
};

const column = (
  name: string,
  [type, db_type]: [S["ColumnOut"]["type"], string],
  rest: Partial<S["ColumnOut"]> = {},
): S["ColumnOut"] => ({
  name,
  type,
  db_type,
  nullable: true,
  comment: null,
  references: null,
  enum: null,
  values: null,
  sensitive: false,
  suggested: false,
  ...rest,
});

const INVOICE: S["TableOut"] = {
  ref: ref("tabSales Invoice"),
  name: "tabSales Invoice",
  rows_estimate: 3240,
  detail: {
    schema: SCHEMA,
    view: false,
    comment: null,
    primary_key: ["name"],
    columns: [
      column("name", ["str", "varchar(140)"], { nullable: false }),
      column("customer", ["str", "varchar(140)"], {
        references: { table: ref("tabCustomer"), column: "name" },
      }),
      column("posting_date", ["date", "date"]),
      column("currency", ["str", "varchar(140)"], { values: ["USD", "EUR", "GBP"] }),
      column("grand_total", ["decimal", "decimal(21,9)"]),
      column("contact_email", ["str", "varchar(140)"], { sensitive: true, suggested: true }),
      column("_assign", ["other", "json"]),
    ],
    sample: [
      {
        name: "ACC-SINV-2027-00412",
        customer: "CUST-01187",
        posting_date: "2027-01-12",
        currency: "USD",
        grand_total: "24000.000000000",
        contact_email: "ap@halvorsen.example",
      },
      {
        name: "ACC-SINV-2027-00415",
        customer: "CUST-00342",
        posting_date: "2027-01-08",
        currency: "EUR",
        grand_total: "18000.000000000",
        contact_email: null,
      },
    ],
  },
};

const PERSON_DETAIL: S["TableDetail"] = {
  schema: SCHEMA,
  view: false,
  comment: null,
  primary_key: ["name"],
  columns: [
    column("name", ["str", "varchar(140)"], { nullable: false }),
    column("sales_person_name", ["str", "varchar(140)"], { sensitive: false, suggested: false }),
    column("parent_sales_person", ["str", "varchar(140)"], {
      references: { table: ref("tabSales Person"), column: "name" },
      comment: "The team this person rolls up to.",
    }),
    column("commission_rate", ["decimal", "decimal(21,9)"]),
  ],
  sample: [
    {
      name: "R-017",
      sales_person_name: "Kenji Watanabe",
      parent_sales_person: "R-001",
      commission_rate: "0.080000000",
    },
  ],
};
const PERSON: S["TableOut"] = {
  ref: ref("tabSales Person"),
  name: "tabSales Person",
  rows_estimate: 132,
  detail: PERSON_DETAIL,
};

/** What an admin reads of the five tables: two with their columns and samples. */
export const TABLES: S["TableOut"][] = [
  INVOICE,
  PERSON,
  ...["tabCustomer", "tabPayment Entry", "tabSales Team"].map((name) => ({
    ref: ref(name),
    name,
    rows_estimate: 2000,
    detail: { ...PERSON_DETAIL, columns: PERSON_DETAIL.columns.slice(0, 2), sample: [] },
  })),
];
