// Planning on Impact (ADR 0016 §7, as amended 25 Nov), shaped like CR-1067 ("Change all the prices in
// the model to Euros and update the calculations"): a planning-only project whose Linker named three
// areas, two models chosen with 20 line items between them, and one area whose model wasn't among
// those chosen. Plus CR-1042's code areas with a model beside them. Synthetic: names, formats and a
// formula's start only, never a cell.
import { at } from "./cr1042";
import type { S } from "./fixtures";

const SOP = "ws-demo/model-sop";
const IC = "ws-demo/model-ic";

const AREAS: [string, string][] = [
  [
    "Updating product price and cost setup",
    "These modules and line items define the unit prices and costs of products which need to be converted to Euros.",
  ],
  [
    "Recalculating net prices on sales transactions",
    "These fields capture net prices on transactions that need to be recalculated or converted into Euros.",
  ],
  [
    "Managing exchange rates and conversion effects",
    "These modules track exchange rates and conversion effects which are needed for Euro translations.",
  ],
];

type Item = [
  module: string,
  name: string,
  formula: string | null,
  areas: number[],
  note: S["PlanNoteOut"] | null,
  links: [reads: number, readBy: number, downstream: number, modules: number],
];

const likely = (why: string): S["PlanNoteOut"] => ({ changes: "likely", why });
const unclear = (why: string): S["PlanNoteOut"] => ({ changes: "unclear", why });
const same = (why: string): S["PlanNoteOut"] => ({ changes: "unlikely", why });

const ECSP = "Unit Cost and List Price";
const SOP_ITEMS: Item[] = [
  [
    ECSP,
    "List Price",
    "Unit Cost / (1 - Target Margin %.Margin %)",
    [0],
    likely(
      "Prices are set from cost and margin in the model's own currency; a Euro price needs a rate applied here.",
    ),
    [2, 3, 4, 2],
  ],
  [
    ECSP,
    "Unit Cost",
    "IF Volume = 0 THEN 0 ELSE 'Recipe - by Month'.Material Cost x Recipe Item Qty",
    [0],
    likely(
      "Costs come from the bill of materials with no currency; converting them changes every price built on them.",
    ),
    [3, 4, 5, 2],
  ],
  [
    ECSP,
    "Volume",
    "'Shipments - Volume by Site'.Volume",
    [0],
    same("Counts units, not money, so a currency change doesn't reach it."),
    [1, 4, 6, 2],
  ],
  [
    ECSP,
    "Total List Price",
    "Volume * List Price",
    [0],
    unclear("Follows List Price; whether totals convert before or after summing isn't said."),
    [2, 1, 2, 1],
  ],
  [
    ECSP,
    "Total Unit Cost",
    "Unit Cost * Volume",
    [0],
    same("Multiplies already converted inputs, so it follows them unchanged."),
    [2, 1, 2, 1],
  ],
  [
    ECSP,
    "Total Margin",
    "Total List Price - Total Unit Cost",
    [0],
    same("A difference of two converted amounts: its formula stays."),
    [2, 0, 0, 0],
  ],
  [
    "What-if Planning",
    "List Price",
    "IF Calendar.Outlook Year = Outlook Set.This Year THEN 'Avg Revenue, Cost, Margin - O",
    [0],
    likely(
      "Copies last year's selling price into the forecast; it would carry the old currency forward.",
    ),
    [3, 1, 1, 1],
  ],
  [
    "What-if Planning",
    "Sales",
    "Volume * List Price",
    [],
    same("Follows List Price; nothing in it names a currency."),
    [2, 0, 0, 0],
  ],
  [
    "Campaign Planning",
    "Campaign Plan ($)",
    "'Campaign Plan (Vol)' * 'Avg Price (per Vol)'",
    [],
    same("Named in dollars but computed from units and price; it follows them."),
    [2, 0, 0, 0],
  ],
  [
    "Model Guide",
    "Reset Model",
    null,
    [],
    same("An instruction text with no amount."),
    [0, 0, 0, 0],
  ],
  [
    "Smoothing, every weight",
    "Miss^2",
    "IF Inputs.period number >= 2 THEN POWER(Inputs.Actuals - Smoothed Level, 2) ELSE IF I",
    [],
    same("A forecast error measure, unaffected by currency."),
    [2, 1, 1, 1],
  ],
  [
    "Trend smoothing (2x/3x), every weight",
    "2x level'-t",
    "IF Inputs.period number = 1 THEN Inputs.Actuals ELSE IF Inputs.period number > 1 TH",
    [],
    same("Smooths history; it converts with its inputs."),
    [3, 1, 1, 1],
  ],
  [
    "Trend smoothing (2x/3x), every weight",
    "3x level'-t",
    "IF Inputs.period number = 1 THEN Inputs.Actuals ELSE IF Inputs.period number > 1 TH",
    [],
    same("Smooths history; it converts with its inputs."),
    [3, 0, 0, 0],
  ],
  [
    "Seasonal smoothing (added/multiplied), every weight pair",
    "S-L+t - S-t",
    "IF Inputs.period number >= 1 AND Inputs.period number <= 12 THEN OFFSET(Inputs.Actual",
    [],
    same("A seasonal difference of history, with no price in it."),
    [2, 0, 0, 0],
  ],
];

const IC_ITEMS: Item[] = [
  ["Product Rates", "Price", null, [0], null, [0, 6, 240, 5]],
  ["Product Rates", "Cost", null, [0], null, [0, 4, 180, 4]],
  [
    "Product Rates",
    "Lowest Deal",
    "Deal Lines.Net Amount[MIN: Deal Lines.Product]",
    [0],
    unclear(
      "Takes the lowest transaction price as is; whether its threshold should move with Euro prices isn't said.",
    ),
    [1, 2, 60, 3],
  ],
  ["Deal Lines", "Net Amount", null, [1], null, [0, 3, 2, 1]],
  [
    "Product Rates",
    "lowest avg price",
    "Deal Lines.'Avg Price / Unit'[MIN: Deal Lines.Product]",
    [],
    unclear("Reads the average selling price per unit; whether it is stored converted isn't said."),
    [1, 1, 0, 0],
  ],
  [
    "Calendar Setup",
    "Plan Year No",
    "1 + PREVIOUS(Plan Year No)",
    [],
    same("Counts years; no amount."),
    [1, 0, 0, 0],
  ],
];

const itemOut =
  (object: string) =>
  (
    [module, name, formula, areas, note, [reads, readBy, down, mods]]: Item,
    i: number,
  ): S["PlanItemOut"] => ({
    ref: `${object}:line_item/${String(i)}`,
    module,
    name,
    format: name === "Reset Model" ? "TEXT" : "NUMBER",
    formula,
    notes: name === "Reset Model" ? "Run Reset Model before loading your own lists." : null,
    rank: i + 1,
    areas,
    in_impact_set: note?.changes !== "unlikely",
    note,
    reads,
    read_by: readBy,
    downstream: down,
    downstream_modules: mods,
  });

const touch = (
  object: string,
  [module, name, kind, via]: [string, string, "reads" | "read_by", number],
): S["PlanTouchOut"] => ({
  ref: `${object}:touch/${module}/${name}`,
  module,
  name,
  why: [{ kind, via: `${object}:line_item/${String(via)}` }],
});

/** Payout lines that read Product Rates: more than the 10 a touch list shows before Show more. */
const PAYOUTS = Array.from({ length: 14 }, (_, i) =>
  touch(IC, ["Reward Payout", `Payout Tier ${String(i + 1)}`, "reads", i % 2]),
);

/** Each area's state over one model's own line items, as the server rolls it up. */
function areasOf(items: S["PlanItemOut"][]): S["PlanAreaOut"][] {
  const ns = [...new Set(items.flatMap((i) => i.areas))].sort();
  return ns.map((n) => {
    const notes = items.filter((i) => i.areas.includes(n)).flatMap((i) => i.note ?? []);
    const has = (c: S["PlanNoteOut"]["changes"]) => notes.some((x) => x.changes === c);
    const state = has("likely")
      ? "likely"
      : has("unclear")
        ? "unclear"
        : notes.length > 0
          ? "unlikely"
          : "not_read";
    return { n, state };
  });
}

const model = (
  [object, label, version]: [string, string, string],
  { items, touches, size }: { items: Item[]; touches: S["PlanTouchOut"][]; size: S["PlanSizeOut"] },
): S["PlanSystemOut"] => ({
  connection_id: "con_planning",
  system: "planner", // a plugin ID; the web names it from its manifest
  object,
  label,
  version,
  latest_version: version,
  state: "done",
  rereading: false,
  areas: areasOf(items.map(itemOut(object))),
  items: items.map(itemOut(object)),
  touches,
  size,
  unmeasured: ["churn_365d", "defect_history", "test_gap", "coordination", "owners"],
});

export const MODELS: S["PlanSystemOut"][] = [
  model([SOP, "Demand and Supply Planning v3.4.1 June 2020 (2)", "2026-11-10T09:00:00.000+0000"], {
    items: SOP_ITEMS,
    touches: [
      touch(SOP, ["Target Margin %", "Margin %", "read_by", 0]),
      touch(SOP, ["Recipe - by Month", "Material Cost", "read_by", 1]),
      touch(SOP, ["Demand Forecast", "Revenue", "reads", 3]),
    ],
    size: {
      line_items: 4,
      line_items_unread: 0,
      modules: 2,
      readers: 3,
      reader_modules: ["Demand Forecast", "What-if Planning"],
      downstream: 8,
    },
  }),
  model([IC, "Sales Rewards Planning v1.3.2 Feb 2021", "2026-11-12T10:00:00.000+0000"], {
    items: IC_ITEMS,
    touches: PAYOUTS,
    size: {
      line_items: 5,
      line_items_unread: 3,
      modules: 2,
      readers: 14,
      reader_modules: ["Reward Payout"],
      downstream: 482,
    },
  }),
];

const refsIn = (n: number) =>
  MODELS.flatMap((m) => m.items.filter((i) => i.areas.includes(n)).map((i) => i.ref));

/** `AreaOut.state` is code's: a planning-only area reads not_read there, its models hold theirs. */
const PLAN_AREAS: S["AreaOut"][] = AREAS.map(([label, why], n) => ({
  n,
  label,
  why,
  state: "not_read",
  files: [],
  functions: [],
  kinds: ["planning"],
  line_items: refsIn(n),
}));

const LINK: S["LinkOut"] = {
  state: "linked",
  at: at("09:59"),
  query_terms: ["change", "all", "prices", "model", "euros", "update", "calculations"],
  repos: [],
  models: [
    {
      object: SOP,
      label: MODELS[0]?.label ?? "",
      tier: "modules",
      terms: ["price", "cost", "selling", "conversion"],
      terms_dropped: 0,
    },
    {
      object: IC,
      label: MODELS[1]?.label ?? "",
      tier: "names",
      terms: ["price", "cost", "net", "amount"],
      terms_dropped: 0,
    },
  ],
};

const unread = (m: S["PlanSystemOut"]): S["PlanSystemOut"] => ({
  ...m,
  size: null,
  areas: m.areas.map((a) => ({ ...a, state: "not_read" as const })),
  items: m.items.map((i) => ({ ...i, note: null, in_impact_set: true })),
});

export type PlanningView = "planning" | "planning_reading";

/** get_cr_impact's fields for a planning-only project: no repo, no file, the models. */
export const PLANNING_VIEWS: Record<PlanningView, Partial<S["ImpactOut"]>> = {
  planning: {
    systems: [],
    files: [],
    touches: [],
    data_models: [],
    link: LINK,
    areas: PLAN_AREAS,
    size: null,
    kinds_connected: ["planning"],
    planning: MODELS,
  },
  planning_reading: {
    state: "exploring",
    reading: "running",
    at: at("09:59"),
    unavailable: "exploring",
    systems: [],
    files: [],
    touches: [],
    data_models: [],
    link: LINK,
    areas: PLAN_AREAS.map((a) => ({ ...a, state: "not_read" as const })),
    size: null,
    kinds_connected: ["planning"],
    planning: MODELS.map(unread),
  },
};

/** CR-1042's code areas with the comp model beside them: the Linker named one area in both. */
export function withPlanning(code: Partial<S["ImpactOut"]>): Partial<S["ImpactOut"]> {
  const [first, ...rest] = code.areas ?? [];
  const both = first && {
    ...first,
    kinds: ["code", "planning"] as S["SystemKind"][],
    line_items: refsIn(0).filter((r) => r.startsWith(IC)),
  };
  const ic = MODELS[1];
  return {
    ...code,
    areas: both ? [both, ...rest] : rest,
    kinds_connected: ["code", "planning"],
    planning: ic
      ? [
          {
            ...ic,
            areas: ic.areas.filter((a) => a.n === 0),
            items: ic.items.map((i) => ({ ...i, areas: i.areas.filter((n) => n === 0) })),
          },
        ]
      : [],
    link: code.link && { ...code.link, models: LINK.models.slice(1) },
  };
}
