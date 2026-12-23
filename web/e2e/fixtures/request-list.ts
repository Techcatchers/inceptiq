// list_crs over an in-memory set of requests, for the Requests list specs:
// every word of `q` must hit the CR number, the title, the request's words or
// the ticket key; counts follow the search only; needs_you is the tab as searched; facets follow the
// others; then the sort, the offset and the limit. As core/cr/request_lists.py does it, in small.
import type { Page } from "@playwright/test";
import { crList, summary } from "../../test/cr-list";
import type { S } from "../../test/fixtures";
import { act, stageAt } from "../../test/stage";
import { crWorld, mockRequests } from "./requests";

type Tab = "mine" | "involved" | "completed" | "archived";
export interface Listed {
  row: S["CrSummary"];
  tab: Tab;
  /** The request's own words, searched but never sent. */
  text: string;
}

export const FINANCE = "department:7d1e5f3a-2b4c-4d6e-8f90-a1b2c3d4e5f6";
const HR = "department:3c2b1a09-8f7e-4d6c-9b5a-0f1e2d3c4b5a";
const NOW = Date.parse("2026-11-26T10:30:00Z");
const ago = (hours: number) => new Date(NOW - hours * 3_600_000).toISOString();

const yours = (label: string) =>
  stageAt({ step: "approve", state: "action", label, action: act(label, { primary: true }) });
const waitsOn = (name: string, id: string) =>
  stageAt({
    step: "understand",
    state: "waiting",
    label: `Waiting on answers from ${name}`,
    waiting_on: [{ kind: "department", id: id.split(":")[1] ?? null, name }],
  });
const TITLES = [
  "Europe region volumes changed to Kgs",
  "Impact of Final variable Pay formula change",
  "List all models and formulas",
  "Change model prices to Euros and update calculations",
  "Impact of changing Safety Stock Units",
  "Planning calculation in forecasting and inventory reporting",
  "Impact of changing safety stock units",
  "Include Retained Earnings and APIC & OCI",
  "Formula for safety stock unit",
  "Goodwill and Intangible Assets in Assets Excluding Cash",
  "Quarterly attainment in Rep Commission Summary",
  "New QTD Bookings formula in Rep Commission Summary",
  "Anaplan module data imports and validation",
  "Are cash flows recorded by calendar year or financial year?",
  "This is a test flow to see what we can get from models",
  "Cash flows should be by calendar year?",
  "Commission accelerator above 120% of quota",
  "Split commission 60/40 when two reps share a deal",
];
const RISK = ["Very Low", "Low", "Medium", "High", "Very High"] as const;

/** Mine: 18 requests, 9 of them yours to act on, 6 waiting on finance; Completed: 5. */
export function anaplanTest(): Listed[] {
  const mine = TITLES.map((title, i): Listed => {
    const stage =
      i % 2 === 0
        ? yours(i % 4 === 0 ? "Approve the behaviour" : "Answer 3 questions")
        : i % 3 === 0
          ? waitsOn("HR and Legal", HR)
          : waitsOn("finance", FINANCE);
    const level = (i % 5) + 1;
    return {
      tab: "mine",
      text:
        i === 10
          ? "Show attainment that compares Monthly Bookings against Quarterly Quota for each rep."
          : `The request as written for ${title.toLowerCase()}.`,
      row: summary({
        id: `CR-${String(1076 - i)}`,
        title,
        stage,
        updated_at: ago(i * 7 + 1),
        created_at: ago(i * 9 + 40),
        risk: i === 5 ? null : { level, label: RISK[level - 1] ?? "Low", phase: "final" },
      }),
    };
  });
  const done = Array.from({ length: 5 }, (_, i): Listed => ({
    tab: "completed",
    text: "Done.",
    row: summary({
      id: `CR-${String(1048 - i)}`,
      title: `Signed contract ${String(i + 1)} for the commission plan`,
      stage: stageAt({ step: "contract", state: "done", label: "Contract v1 signed" }),
      updated_at: ago(200 + i * 10),
    }),
  }));
  return [...mine, ...done];
}

/** Mine: `n` requests, none yours, for Show more. */
export const many = (n: number): Listed[] =>
  Array.from({ length: n }, (_, i) => ({
    tab: "mine",
    text: "",
    row: summary({
      id: `CR-${String(1100 + n - i)}`,
      title: `Synthetic request ${String(i + 1)}: cap the quarterly SPIF at the plan's target`,
      stage: waitsOn("finance", FINANCE),
      updated_at: ago(i + 1),
    }),
  }));

const terms = (q: string) => q.trim().toLowerCase().split(/\s+/).filter(Boolean);

function hits(x: Listed, words: string[]): S["CrSummary"]["match"] | false {
  let inText = false;
  for (const w of words) {
    const digits = w.replace(/^cr-?/, "");
    const id = /^\d+$/.test(digits) && x.row.id.slice(3).startsWith(digits);
    const title = x.row.title.toLowerCase().includes(w);
    const key = x.row.external?.key.toLowerCase() === w;
    const text = x.text.toLowerCase().includes(w);
    if (!id && !title && !key && !text) return false;
    if (!id && !title && !key) inText = true;
  }
  return inText ? { field: "text", snippet: `…${x.text.slice(16)}` } : null;
}

const SORTS: Record<string, (a: S["CrSummary"], b: S["CrSummary"]) => number> = {
  updated: (a, b) => b.updated_at.localeCompare(a.updated_at),
  updated_asc: (a, b) => a.updated_at.localeCompare(b.updated_at),
  created: (a, b) => b.created_at.localeCompare(a.created_at),
  risk: (a, b) => (b.risk?.level ?? 0) - (a.risk?.level ?? 0) || SORTS.updated?.(a, b) || 0,
};

/** One list_crs answer for `params`. */
function answer(all: Listed[], params: URLSearchParams): S["CrList"] {
  const words = terms(params.get("q") ?? "");
  const searched = all.flatMap((x) => {
    const match = hits(x, words);
    return match === false ? [] : [{ ...x, row: { ...x.row, match } }];
  });
  const tab = (params.get("scope") ?? "mine") as Tab;
  const count = (t: Tab) => searched.filter((x) => x.tab === t).length;
  const inTab = searched.filter((x) => x.tab === tab).map((x) => x.row);
  const toggled = inTab.filter((r) => r.needs_you || params.get("needs_you") !== "true");
  const waiting = params.get("waiting");
  const key = (w: S["WaitsOn"]) => `${w.kind}:${w.id ?? ""}`;
  const shown = toggled.filter(
    (r) => !waiting || r.stage.waiting_on.some((w) => key(w) === waiting),
  );
  const facet = new Map<string, { id: string; label: string; count: number }>();
  for (const r of toggled)
    for (const w of r.stage.waiting_on) {
      const f = facet.get(key(w)) ?? { id: key(w), label: w.name, count: 0 };
      facet.set(key(w), { ...f, count: f.count + 1 });
    }
  const offset = Number(params.get("offset") ?? 0);
  const limit = Number(params.get("limit") ?? 25);
  const sorted = [...shown].sort(SORTS[params.get("sort") ?? "updated"]);
  return crList(sorted.slice(offset, offset + limit), {
    total: shown.length,
    counts: {
      mine: count("mine"),
      involved: count("involved"),
      completed: count("completed"),
      archived: count("archived"),
    },
    needs_you: inTab.filter((r) => r.needs_you).length,
    facets: { waiting: [...facet.values()], raised_by: [] },
  });
}

/** Sign in, serve the CR routes, and list_crs over `all`; `fail` answers 503 while it's true, and
 * `hold` never answers. Returns each list query asked. */
export async function serveRequestList(
  page: Page,
  all: Listed[],
  o: { fail?: () => boolean; hold?: () => boolean } = {},
): Promise<URLSearchParams[]> {
  const asked: URLSearchParams[] = [];
  await mockRequests(page, crWorld({}));
  await page.route(/\/api\/projects\/[^/]+\/crs\?/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const params = new URL(route.request().url()).searchParams;
    asked.push(params);
    if (o.hold?.()) return;
    if (o.fail?.())
      return route.fulfill({ status: 503, json: { detail: "INCEPTIQ didn't respond." } });
    return route.fulfill({ json: answer(all, params) });
  });
  return asked;
}
