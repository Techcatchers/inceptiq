// The Knowledge base's synthetic API (ADR 0017 §2), for the Vitest suites and the Playwright specs:
// a project with GitHub (two repos), Anaplan (models, one refused) and a database, an entry with its
// neighbourhood, decisions on one key, and contract versions. Times are relative to now, so "2 days
// ago" stays true. Shapes are the generated types, so a backend change fails the typecheck.
import type { components } from "@/lib/api/schema";
import { ANAPLAN, CONNECTION } from "./fixtures";

type S = components["schemas"];

const ago = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString();
const SHA = "0993447a1b2c3d4e5f60718293a4b5c6d7e8f901";
const SHA2 = "b77d0e1a2b3c4d5e6f708192a3b4c5d6e7f80912";

const checks = (over: Partial<S["KbChecks"]> = {}): S["KbChecks"] => ({
  indexer: null,
  name_only: null,
  cross_language: null,
  refs: null,
  embedded: null,
  ...over,
});

const resource = (over: Partial<S["KbResource"]> & Pick<S["KbResource"], "ref" | "name">) =>
  ({
    kind: "repo",
    status: "ok",
    version: SHA,
    synced_at: ago(48),
    seconds: 41,
    error: null,
    reason: null,
    missing: false,
    nodes: {},
    edges: {},
    versions: [],
    drift: false,
    embeddings: null,
    checks: checks(),
    ...over,
  }) satisfies S["KbResource"];

const KB_GITHUB: S["KbSource"] = {
  connection: CONNECTION,
  resources: [
    resource({
      ref: "kestrel-co/erpnext",
      name: "kestrel-co/erpnext",
      nodes: { file: 3_960, symbol: 29_104 },
      edges: { calls: 69_000, contains: 32_000 },
      checks: checks({ indexer: "codegraph@1.2.0", name_only: 7_949, cross_language: 12_160 }),
    }),
    resource({
      ref: "kestrel-co/comp-sync",
      name: "kestrel-co/comp-sync",
      version: SHA2,
      nodes: { file: 36 },
      edges: { calls: 544 },
      checks: checks({ indexer: "codegraph@1.2.0", name_only: 0, cross_language: 0 }),
    }),
  ],
  stale: [],
};

const KB_ANAPLAN: S["KbSource"] = {
  connection: { ...ANAPLAN, enabled: true, created_by: "sofia.lindqvist" },
  resources: [
    resource({
      ref: "m_comp",
      name: "IQ Comp Plan",
      kind: "model",
      version: "2026-11-14T09:39:00+0000",
      synced_at: ago(120),
      nodes: { model: 1, module: 41, line_item: 1_800 },
      edges: { reads: 4_520 },
      embeddings: { embeddable: 1_800, embedded: 1_799, stale: 0 },
      checks: checks({
        indexer: "plan@1+embed:87743e5e",
        refs: { matched: 3_192, tokenizer_only: 112, api_only: 234, unresolved: 146 },
        embedded: 1_799,
      }),
    }),
    resource({
      ref: "m_q3",
      name: "Q3 Forecast",
      kind: "model",
      status: "failed",
      version: null,
      synced_at: ago(120),
      error:
        "your login can see this model but can't open it: ask its owner to add you, or pick another model",
      reason: "model_not_open",
      nodes: { line_item: 412 },
    }),
  ],
  stale: [
    { object: "m_q3", why: "unreadable", nodes: 412, edges: 980, chunks: 400, read_at: ago(216) },
  ],
};

export const KB_SOURCES: S["KbSources"] = {
  totals: {
    nodes: { file: 3_996, symbol: 29_104, model: 1, module: 41, line_item: 2_212 },
    edges: { calls: 69_544, contains: 32_000, reads: 4_520 },
    chunks: 2_199,
    decisions: 31,
    contracts: 2,
  },
  sources: [KB_GITHUB, KB_ANAPLAN],
};

export const KB_NODE: S["KbNode"] = {
  id: 13_835,
  kind: "symbol",
  name: "calculate_commission",
  ref: "erpnext/controllers/selling_controller.py::SellingController.calculate_commission",
  system: "github",
  object: "kestrel-co/erpnext",
  path: "erpnext/controllers/selling_controller.py",
  start_line: 259,
  end_line: 291,
  symbol_kind: "method",
  is_test: false,
  source_version: SHA,
  observed_at: ago(48),
};

const node = (id: number, name: string, over: Partial<S["KbNode"]> = {}): S["KbNode"] => ({
  ...KB_NODE,
  id,
  name,
  ref: `ref-${String(id)}`,
  path: `erpnext/controllers/${name}.py`,
  start_line: id % 900,
  end_line: null,
  ...over,
});

export const KB_ENTRY: S["KbEntry"] = {
  node: KB_NODE,
  signature: "def calculate_commission(self)",
  docstring: null,
  attrs: {},
  source: {
    connection_id: CONNECTION.id,
    plugin_id: "github",
    object: "kestrel-co/erpnext",
    version: SHA,
    path: KB_NODE.path,
    lines: [259, 291],
    observed_at: ago(48),
    url: "https://github.com/kestrel-co/erpnext/blob/0993447/erpnext/controllers/selling_controller.py#L259-L291",
  },
  chunk: null,
  links: [
    { direction: "in", kind: "contains", total: 1, heuristic: 0 },
    { direction: "in", kind: "calls", total: 4, heuristic: 2 },
    { direction: "out", kind: "calls", total: 4, heuristic: 4 },
  ],
  findings: [{ kind: "name_only", direction: "out", count: 4, of: 4 }],
  used_in: {
    contracts: [{ cr: "CR-1042", version: 2, status: "signed", system: "ERPNext" }],
    explorations: [],
  },
};

const neighbour = (n: S["KbNode"], heuristic: boolean): S["KbNeighbour"] => ({ ...n, heuristic });

export const KB_NEIGHBOURS: S["KbNeighbours"] = {
  groups: [
    {
      direction: "in",
      kind: "contains",
      total: 1,
      nodes: [neighbour(node(201, "SellingController", { symbol_kind: "class" }), false)],
    },
    {
      direction: "in",
      kind: "calls",
      total: 4,
      nodes: [
        neighbour(node(202, "calculate_taxes_and_totals"), false),
        neighbour(node(203, "before_update_after_submit"), false),
        neighbour(node(204, "calculate_taxes_and_totals_js", { symbol_kind: "function" }), true),
        neighbour(node(205, "sales_common.js", { kind: "file", symbol_kind: null }), true),
      ],
    },
    {
      direction: "out",
      kind: "calls",
      total: 4,
      nodes: [
        neighbour(
          node(301, "flt", { symbol_kind: "function", path: "banking/src/lib/numbers.ts" }),
          true,
        ),
        neighbour(
          node(302, "_", { symbol_kind: "function", path: "banking/src/lib/translate.ts" }),
          true,
        ),
        neighbour(node(303, "format", { symbol_kind: "function" }), true),
        neighbour(node(304, "get", { symbol_kind: "function" }), true),
      ],
    },
  ],
};

/** Browse's first page for "commission": 2 of 62, so Show more has 60 more. */
export const KB_NODES: S["KbNodePage"] = {
  items: [
    KB_NODE,
    node(400, "Final Variable Pay", {
      kind: "line_item",
      symbol_kind: null,
      system: "anaplan",
      object: "IQ Comp Plan",
      path: null,
    }),
  ],
  total: 62,
  next_cursor: "c2",
};

export const KB_NODES_MORE: S["KbNodePage"] = {
  items: Array.from({ length: 50 }, (_, i) => node(500 + i, `commission_helper_${String(i)}`)),
  total: 62,
  next_cursor: null,
};

const person = (id: string, name: string) => ({ id, display_name: name });
const FINANCE = { id: "00000000-0000-4000-8000-00000000f1a0", name: "Finance" };

const row = (over: Partial<S["KbDecisionRow"]> & Pick<S["KbDecisionRow"], "id" | "value">) =>
  ({
    key: "commission.basis.customer_credits",
    scope: { segment: "every segment" },
    status: "confirmed",
    department: FINANCE,
    by: person("00000000-0000-4000-8000-0000000000p1", "Priya Raman"),
    at: ago(24 * 6),
    valid_until: null,
    cr: "CR-0991",
    project: { id: "prj_comp", name: "Commission FY27" },
    reuses: 2,
    superseded_by: null,
    ...over,
  }) satisfies S["KbDecisionRow"];

export const KB_D142 = row({ id: "D-0142", value: "Customer credits reduce the commission basis" });
export const KB_D184 = row({
  id: "D-0184",
  value: "Customer credits reduce the basis, except credits for returned hardware",
  at: ago(24 * 3),
  cr: "CR-1047",
  reuses: 0,
});

export const KB_DECISIONS: S["KbDecisionPage"] = {
  items: [KB_D184, KB_D142],
  total: 43,
  next_cursor: "d2",
};

export const KB_DECISION: S["KbDecision"] = {
  decision: KB_D142,
  given_against: { "comp_sync/basis.py": SHA2.slice(0, 7) },
  rules: { credits_reduce_basis: true, credit_scope: "customer" },
  decided_on: { cr: "CR-0991", question_id: "q3", label: "D3" },
  reused_by: [
    {
      cr: "CR-1043",
      title: "From Q2, the accelerator above 120% of quota rises to 2×",
      question_id: "q2",
      label: "D2",
      at: ago(24),
      cr_status: "in_business_review",
    },
  ],
  holders_open: ["CR-1043"],
  on_key: [KB_D184, KB_D142],
  events: [],
};

export const KB_RETIRED: S["KbDecision"] = {
  ...KB_DECISION,
  decision: { ...KB_D142, status: "retired" },
  events: [
    {
      type: "retired",
      by: person("00000000-0000-4000-8000-0000000000s1", "Sofia Lindqvist"),
      at: new Date().toISOString(),
      reason: "Finance changed the policy",
      superseded_by: null,
    },
  ],
};

export const KB_CONTRACTS: S["KbContractPage"] = {
  items: [
    {
      cr: "CR-1042",
      title: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
      version: 2,
      status: "signed",
      created_at: ago(48),
      signed_at: ago(20),
      approved_alone: false,
      systems: [
        { id: "comp-sync", label: "comp-sync", roles: ["change_target"], refs: ["a", "b"] },
        { id: "anaplan", label: "IQ Comp Plan", roles: ["change_target"], refs: ["c"] },
      ],
      decisions: 5,
      scenarios: 12,
      signers: 2,
    },
    {
      cr: "CR-1042",
      title: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
      version: 1,
      status: "superseded",
      created_at: ago(72),
      signed_at: null,
      approved_alone: false,
      systems: [],
      decisions: 4,
      scenarios: 11,
      signers: 2,
    },
  ],
  total: 2,
  next_cursor: null,
};

/** A line item: its formula, and an embedded chunk the API couldn't check (stale null). */
export const KB_LINE_ITEM: S["KbEntry"] = {
  ...KB_ENTRY,
  node: {
    ...KB_NODE,
    id: 400,
    kind: "line_item",
    name: "Final Variable Pay",
    symbol_kind: null,
    system: "anaplan",
    object: "IQ Comp Plan",
    path: null,
    start_line: null,
    end_line: null,
  },
  signature: null,
  attrs: { formula: "IF Hitting Plan THEN Tier Commission ELSE 0", notes: "Paid monthly" },
  source: {
    ...KB_ENTRY.source,
    plugin_id: "anaplan",
    object: "IQ Comp Plan",
    path: null,
    lines: [],
    url: null,
  },
  chunk: { text: "Final Variable Pay: IF Hitting Plan", created_at: ago(120), stale: null },
  findings: [],
  used_in: { contracts: [], explorations: [] },
};
