// CR-1042's Impact once ADR 0016's Linker has run (the approved impact-areas design): four
// areas over the mapped files, the request's own words found outside them, the server's counts, and
// the not-linked and text-only cases. Synthetic only: paths and line numbers, never source text.
import { at } from "./cr1042";
import { BASIS, ERP, FILES, range, SHA, SYNC, urlOf } from "./cr1042-impact-files";
import type { S } from "./fixtures";

const CONTROLLER = "erpnext/controllers/selling_controller.py";
const RETURNS = "erpnext/controllers/sales_and_purchase_return.py";
const PAYOUT = "erpnext/selling/commission/payout.py";

const concept = (area: number, terms: string[]): S["WhyOut"] => ({
  kind: "concept",
  via: null,
  terms,
  heuristic: false,
  area,
});

/** The areas, in the Linker's order: [label, the Linker's why, state, [path, function names][]]. */
const AREAS: [string, string, S["AreaState"], [string, string[]][]][] = [
  [
    "Which invoice amounts a rep is paid on",
    "The commission basis decides which amounts count.",
    "likely",
    [
      [BASIS, ["commission_basis"]],
      [CONTROLLER, ["SellingController.calculate_commission"]],
    ],
  ],
  [
    "Which commission policy applies, and from when",
    "A policy is picked by date; the request moves the rate from next quarter.",
    "likely",
    [[BASIS, ["policy_for", "quarter_of"]]],
  ],
  [
    "What's sent to the comp model",
    "Closed deals are sent on to the comp model, which pays them.",
    "likely",
    [["comp_sync/export.py", ["build_payout_rows"]]],
  ],
  [
    "How customer credits are recorded",
    "Credit notes are made from the invoice they return.",
    "unlikely",
    [[RETURNS, ["make_return_doc", "validate_return_against"]]],
  ],
];

/** The Linker's terms that hit each function (its `concept` why). */
const MEANING: Record<string, string[]> = {
  commission_basis: ["basis", "net"],
  policy_for: ["policy", "posting"],
  quarter_of: ["quarter"],
  build_payout_rows: ["payout"],
  make_return_doc: ["return"],
  validate_return_against: ["return"],
};

const objectOf = (path: string) => (path.startsWith("comp_sync/") ? SYNC : ERP);

const areaOut = (area: (typeof AREAS)[number], rolled: S["AreaState"] = area[2]): S["AreaOut"] => {
  const [label, why, , files] = area;
  return {
    n: AREAS.indexOf(area),
    label,
    why,
    state: rolled,
    files: files.map(([path]) => ({ object: objectOf(path), path })),
    functions: files.flatMap(([path, names]) => names.map((n) => `${path}::${n}`)),
    kinds: ["code"],
    line_items: [],
  };
};

/** A function outside the areas the request's words found: posts commission from stored amounts. */
const PAYOUT_FILE: S["FileOut"] = {
  object: ERP,
  path: PAYOUT,
  url: urlOf(ERP, PAYOUT),
  rank: 6,
  why: [{ kind: "text_hit", via: null, terms: ["commission"], heuristic: false, area: null }],
  in_impact_set: true,
  owners: [],
  churn_365d: 1,
  fix_commits_365d: 0,
  test_files: ["erpnext/selling/tests/test_payout.py"],
  decisions: [],
  symbols: [
    {
      ref: `${PAYOUT}::make_commission_entries`,
      name: "make_commission_entries",
      symbol_kind: "function",
      start_line: 30,
      end_line: 58,
      signature: null,
      rank: 9,
      why: [{ kind: "text_hit", via: null, terms: ["commission"], heuristic: false, area: null }],
      call_sites: 1,
      note: {
        changes: "unlikely",
        why: "Posts commission entries from the amounts already stored. It reads policy_for's answer, so it follows the change.",
        lines: range(33, 36),
        url: urlOf(ERP, PAYOUT, "#L33-L36"),
      },
    },
  ],
};

/** FILES with each area function's concept why added beside its text hit. */
const withMeaning = (files: S["FileOut"][]) =>
  files.map((f) => ({
    ...f,
    symbols: f.symbols.map((s) => {
      const i = AREAS.findIndex(([, , , fs]) =>
        fs.some(([p, ns]) => p === f.path && ns.includes(s.name)),
      );
      const terms = MEANING[s.name];
      return i >= 0 && terms ? { ...s, why: [...s.why, concept(i, terms)] } : s;
    }),
  }));

const noTextHits = (why: S["WhyOut"][]) => why.filter((w) => w.kind !== "text_hit");

const LINK: S["LinkOut"] = {
  state: "linked",
  at: at("09:59"),
  query_terms: ["commission", "closed", "deals", "net", "customer", "credits", "quarter"],
  repos: [
    {
      object: ERP,
      tier: "full",
      terms: ["basis", "net", "policy", "posting", "return", "quarter"],
      terms_dropped: 0,
    },
    { object: SYNC, tier: "files", terms: ["payout"], terms_dropped: 1 },
  ],
  models: [],
};

export const SIZE: S["SizeOut"] = {
  files: 3,
  functions: 6,
  functions_unread: 1,
  call_sites: 3,
  call_site_files: [
    "erpnext/accounts/doctype/sales_invoice/sales_invoice.py",
    PAYOUT,
    "comp_sync/main.py",
  ],
  call_sites_in_tests: 0,
  untested_files: 1,
  untested_paths: [BASIS],
  owners: 3,
  owners_known: [
    { name: "Ola Nwosu", person_id: "per_ola.nwosu" },
    { name: "Kenji Watanabe", person_id: "per_kenji.watanabe" },
  ],
  owners_unknown: 1,
  commits: { [ERP]: (SHA[ERP] ?? "").slice(0, 7), [SYNC]: (SHA[SYNC] ?? "").slice(0, 7) },
};

const unread = (f: S["FileOut"]) => ({
  ...f,
  symbols: f.symbols.map((s) => ({ ...s, note: null })),
});
const MAPPED = [...withMeaning(FILES), PAYOUT_FILE];

export type AreasView =
  "linking" | "areas_reading" | "areas" | "areas_failed" | "no_words" | "not_linked" | "text_only";

/** get_cr_impact's fields for each view, over the CR-1042 base. */
export const AREA_VIEWS: Record<AreasView, Partial<S["ImpactOut"]>> = {
  linking: {
    state: "exploring",
    reading: "not_run",
    at: null,
    unavailable: "exploring",
    files: [],
    touches: [],
    link: null,
  },
  areas_reading: {
    state: "exploring",
    reading: "running",
    at: at("09:59"),
    unavailable: "exploring",
    files: MAPPED.map(unread),
    link: LINK,
    areas: AREAS.map((a) => areaOut(a, "not_read")),
  },
  areas: { files: MAPPED, link: LINK, areas: AREAS.map((a) => areaOut(a)), size: SIZE },
  areas_failed: {
    state: "failed",
    reading: "failed",
    reading_reason: "timeout",
    unavailable: "read_failed",
    files: MAPPED.map(unread),
    link: LINK,
    areas: AREAS.map((a) => areaOut(a, "not_read")),
  },
  // The 1060 shape: none of the request's words is in the code, so only the code's own linked.
  no_words: {
    files: withMeaning(FILES)
      .filter((f) => f.symbols.some((s) => s.why.some((w) => w.kind === "concept")))
      .map((f) => ({
        ...f,
        why: noTextHits(f.why),
        symbols: f.symbols
          .filter((s) => s.why.some((w) => w.kind === "concept"))
          .map((s) => ({ ...s, why: noTextHits(s.why) })),
      })),
    data_models: [],
    link: { ...LINK, query_terms: ["stack", "commission", "accelerator"] },
    areas: AREAS.map((a) => areaOut(a)),
    size: {
      ...SIZE,
      functions: 5,
      functions_unread: 0,
      call_sites: 2,
      call_sites_in_tests: 2,
      call_site_files: [
        "erpnext/selling/tests/test_basis.py",
        "erpnext/selling/tests/test_basis.py",
      ],
    },
  },
  not_linked: {
    files: withMeaning(FILES).filter((f) => f.path === RETURNS),
    touches: [],
    data_models: [],
    link: {
      state: "not_linked",
      at: at("09:59"),
      query_terms: ["listeners", "favourite", "songs", "list", "app"],
      repos: [{ object: ERP, tier: "full", terms: ["return", "credit"], terms_dropped: 0 }],
      models: [],
    },
    areas: AREAS.slice(3).map((a) => areaOut(a)),
  },
  text_only: {
    files: FILES,
    link: { ...LINK, state: "text_only", repos: [] },
    areas: [],
    size: SIZE,
  },
};
