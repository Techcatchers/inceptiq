// CR-1042's mapped code (ADR 0007), for test/cr1042-impact.ts: the files the index found, each with the
// functions it chose and LOGIQ's notes, and what those functions touch. Synthetic only: paths and line
// numbers, never source text. erpnext's files and lines link (its plugin gave a `url`); comp-sync's don't.
import { PEOPLE, type S } from "./fixtures";

export const ERP = "kestrel-co/erpnext";
export const SYNC = "kestrel-co/comp-sync";
export const SHA: Record<string, string> = {
  [ERP]: `a91f0c2${"0".repeat(33)}`,
  [SYNC]: `4be19d7${"0".repeat(33)}`,
};
export const BASIS = "erpnext/selling/commission/basis.py";
const CONTROLLER = "erpnext/controllers/selling_controller.py";
const INVOICE = "erpnext/accounts/doctype/sales_invoice/sales_invoice.py";

/** A link at the snapshot commit, as the code plugin would build it; comp-sync's plugin gives none. */
export const urlOf = (repo: string, path: string, lines = "") =>
  repo === ERP ? `https://github.example/${repo}/blob/${SHA[repo] ?? ""}/${path}${lines}` : null;

export const person = (login: string): S["PersonRef"] => {
  const p = PEOPLE.find((x) => x.login === login);
  if (!p) throw new Error(login);
  return { id: p.id, display_name: p.display_name ?? p.login };
};
const OLA = person("ola.nwosu");
const KENJI = person("kenji.watanabe");

const why = (kind: S["WhyKind"], via: string | null = null): S["WhyOut"] => ({
  kind,
  via,
  terms: kind === "text_hit" ? ["commission"] : [],
  heuristic: false,
  area: null,
});
export const range = (a: number, b: number) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

type Changes = S["NoteOut"]["changes"];
/** A chosen function: name, its lines, its rank, and LOGIQ's note (none past the cap). */
type Fn = [string, [number, number], number, [Changes, string, number[]]?];

function symbolOf(repo: string, path: string, [name, [start, end], rank, note]: Fn) {
  const span = note && `#L${String(Math.min(...note[2]))}-L${String(Math.max(...note[2]))}`;
  return {
    ref: `${path}::${name}`,
    name,
    symbol_kind: "function",
    start_line: start,
    end_line: end,
    signature: null,
    rank,
    why: [why("text_hit")],
    call_sites: 2,
    note: note
      ? { changes: note[0], why: note[1], lines: note[2], url: urlOf(repo, path, span) }
      : null,
  } satisfies S["SymbolOut"];
}

const author = (name: string, status: S["AuthorStatus"], ref: S["PersonRef"] | null) => ({
  kind: "author" as const,
  name,
  status,
  person: ref,
});

type Facts = Pick<S["FileOut"], "owners" | "fix_commits_365d" | "test_files">;

/** CR-1042's questions LOGIQ raised from a function in the file (ADR 0008 §4, step 1). */
const DECISION: Record<string, S["DecisionTag"]> = {
  D1: { key: "comp.policy.by", label: "D1", question_id: "Q-1042-01" },
  D2: { key: "crm.deal.amendments", label: "D2", question_id: "Q-1042-02" },
  D3a: { key: "finance.credits.on_account", label: "D3a", question_id: "Q-1042-06" },
};
const TAGS: Record<string, string[]> = {
  [BASIS]: ["D1", "D3a"],
  [CONTROLLER]: ["D3a"],
  "comp_sync/export.py": ["D2"],
};

function file(at: { repo: string; path: string; rank: number }, fns: Fn[], facts: Facts) {
  return {
    object: at.repo,
    path: at.path,
    url: urlOf(at.repo, at.path),
    rank: at.rank,
    why: [why("text_hit")],
    in_impact_set: fns.length > 0,
    churn_365d: 4,
    symbols: fns.map((fn) => symbolOf(at.repo, at.path, fn)),
    decisions: (TAGS[at.path] ?? []).flatMap((label) => DECISION[label] ?? []),
    ...facts,
  } satisfies S["FileOut"];
}

const unmeasured = { fix_commits_365d: null, test_files: null };

export const FILES: S["FileOut"][] = [
  file(
    { repo: ERP, path: BASIS, rank: 1 },
    [
      [
        "commission_basis",
        [48, 77],
        1,
        [
          "likely",
          "Nets only credit notes raised against this invoice. An on-account credit never reaches the basis, and D3a counts it when Finance tagged it to the deal.",
          [58, 61, 62, 63, 64],
        ],
      ],
      [
        "policy_for",
        [80, 96],
        2,
        [
          "likely",
          "Picks the commission policy by the invoice's posting date. D1 says the policy in force when the deal closed.",
          range(84, 86),
        ],
      ],
      [
        "quarter_of",
        [99, 104],
        5,
        [
          "unlikely",
          "Maps a date to its fiscal quarter. It works the same whichever date the policy uses.",
          range(100, 103),
        ],
      ],
      ["_legacy_basis", [140, 212], 13],
    ],
    {
      owners: [author("Ola Nwosu", "member", OLA), author("Ravi Okafor", "unknown", null)],
      fix_commits_365d: 5,
      test_files: [],
    },
  ),
  file(
    { repo: ERP, path: CONTROLLER, rank: 2 },
    [
      [
        "SellingController.calculate_commission",
        [412, 431],
        3,
        [
          "likely",
          "Stores the commission when the invoice is saved. A later credit note never lowers it, so the netting has to reach this step.",
          range(418, 424),
        ],
      ],
      [
        "SellingController.calculate_contribution",
        [433, 452],
        4,
        [
          "unclear",
          "Splits the commission across the sales team. Whether it changes depends on where the netting lands: before the split, or in each person's share.",
          range(440, 446),
        ],
      ],
    ],
    {
      owners: [
        { kind: "team", name: "@kestrel-co/erp-devs", status: null, person: null },
        author("Kenji Watanabe", "member", KENJI),
      ],
      fix_commits_365d: 3,
      test_files: ["erpnext/controllers/tests/test_selling_controller.py"],
    },
  ),
  file(
    { repo: SYNC, path: "comp_sync/export.py", rank: 1 },
    [
      [
        "build_payout_rows",
        [22, 58],
        1,
        [
          "likely",
          "Sends the deal's amount at close. D2 re-bases on the amended value, so the amended amount and its date have to go too.",
          range(31, 39),
        ],
      ],
    ],
    {
      owners: [author("Kenji Watanabe", "member", KENJI)],
      fix_commits_365d: 1,
      test_files: ["tests/test_export.py"],
    },
  ),
  file(
    { repo: ERP, path: "erpnext/controllers/sales_and_purchase_return.py", rank: 3 },
    [
      [
        "make_return_doc",
        [340, 380],
        6,
        [
          "unlikely",
          "Builds the credit note from its invoice. It copies the sales team and sets no commission.",
          range(352, 355),
        ],
      ],
      [
        "validate_return_against",
        [55, 90],
        7,
        [
          "unlikely",
          "Checks a credit note points at a real invoice. The netting doesn't depend on it.",
          range(61, 66),
        ],
      ],
    ],
    { owners: [author("Ola Nwosu", "member", OLA)], ...unmeasured },
  ),
  file(
    { repo: ERP, path: INVOICE, rank: 4 },
    [
      [
        "SalesInvoice.on_submit",
        [395, 420],
        8,
        [
          "unlikely",
          "Posts the invoice to the ledger with the stored commission. It writes nothing new.",
          range(402, 405),
        ],
      ],
    ],
    { owners: [], fix_commits_365d: 0, test_files: null },
  ),
  file({ repo: ERP, path: "erpnext/selling/doctype/sales_team/sales_team.py", rank: 5 }, [], {
    owners: [],
    ...unmeasured,
  }),
];

/** One graph hop: [name, path, start, end], and how it's reached from a chosen function. */
const touch = ([name, path, start, end]: [string, string, number, number], w: S["WhyOut"]) => ({
  ref: `${path}::${name}`,
  name,
  symbol_kind: "function",
  path,
  start_line: start,
  end_line: end,
  why: [w],
});

export const TOUCHES: S["TouchOut"][] = [
  touch(
    ["make_commission_entries", "erpnext/selling/commission/payout.py", 33, 33],
    why("called_by", `${BASIS}::policy_for`),
  ),
  touch(["return_totals", BASIS, 20, 41], why("calls", `${BASIS}::commission_basis`)),
  touch(
    ["SellingController", CONTROLLER, 27, 980],
    why("contains", `${CONTROLLER}::SellingController.calculate_commission`),
  ),
  touch(
    ["SalesInvoice.validate", INVOICE, 301, 301],
    why("called_by", `${CONTROLLER}::SellingController.calculate_commission`),
  ),
];

const model = (path: string, rank: number, terms: string[] | null): S["DataModelOut"] => ({
  object: ERP,
  path,
  url: urlOf(ERP, path),
  rank,
  why: [
    terms
      ? { kind: "text_hit", via: null, terms, heuristic: false, area: null }
      : { kind: "semantic", via: null, terms: [], heuristic: false, area: null },
  ],
});

/** The approved impact-data-models artifact's five, by rank; the last a semantic match. */
export const DATA_MODELS: S["DataModelOut"][] = [
  model("erpnext/accounts/doctype/sales_invoice/sales_invoice.json", 1, ["commission", "credit"]),
  model("erpnext/selling/doctype/sales_team/sales_team.json", 2, ["commission"]),
  model("erpnext/selling/doctype/sales_partner/sales_partner.json", 3, ["commission"]),
  model("erpnext/accounts/doctype/journal_entry/journal_entry.json", 4, ["credit"]),
  model("erpnext/setup/doctype/sales_person/sales_person.json", 5, null),
];
