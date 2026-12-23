// The Evaluation view's words: each section's name and what it
// judges, a section pick in words, and each code gate in plain words. The web keeps this one table of
// names; the sections, their order and every score come from `evaluation.systems[].sections`.
import { byRun, type EvalSection, type Evaluation, type Section } from "./pick-schemas";
import type { System } from "./schemas";

export const SECTION_NAMES: Record<Section, string> = {
  logic: "Logic",
  params: "Params",
  edge_cases: "Edge cases",
  explanation: "Explanation",
  draft: "Draft",
};

const CITED: Record<System["kind"], string> = {
  code: "code",
  planning: "formulas",
  database: "schema",
};

/** What a section judges, on one meta line. */
export function sectionJudges(section: Section, system: Pick<System, "kind" | "label">): string {
  if (section === "logic") return `Faithful to the request and the cited ${CITED[system.kind]}`;
  if (section === "params") return "Uses the decided parameters";
  if (section === "edge_cases")
    return "Sensible results on every case, its own and the other run's";
  if (section === "explanation") return "Clear today and after lines";
  return `The change it suggests to ${system.label}`;
}

/** A section's pick in words, read in its row header: "→ Run 2 higher", "Both good", "Tie". */
export function sectionPick(s: Pick<EvalSection, "pick" | "order_flip">): string {
  if (s.order_flip) return "Tie · the score changed with the order";
  if (s.pick === "both") return "Both good";
  if (s.pick === "tie") return "Tie";
  return `→ Run ${s.pick} higher`;
}

const CHECKS: Record<string, string> = {
  cites: "Its cites hold",
  ast: "The sandbox accepted its code",
  trace: "Its trace reached what it cites",
  execution: "Every call ran, and its figures held",
  figures: "It stated no figure it wasn't given",
  draft: "Its draft passed check 6",
  claims: "Every scenario's claim moved an output",
};
export const checkWords = (check: string) => CHECKS[check] ?? check;

/** The five levels, for "How the levels read". */
export const LEVELS = [
  [4, "Right"],
  [3, "Mostly right"],
  [2, "Partly right"],
  [1, "Mostly wrong"],
  [0, "Wrong"],
] as const;

/** "Run 2 scored higher" and "54 to 49.5, of 60" (the higher run's total first), from the API's. */
export function overallWords(o: NonNullable<Evaluation["overall"]>): {
  lead: string;
  score: string;
} {
  const one = byRun(o.total, 1) ?? 0;
  const two = byRun(o.total, 2) ?? 0;
  const [a, b] = o.pick === "2" ? [two, one] : [one, two];
  const lead =
    o.pick === "1" || o.pick === "2" ? `Run ${o.pick} scored higher` : "the runs scored the same";
  return { lead, score: `${String(a)} to ${String(b)}, of ${String(o.max)}` };
}

/** Where a param's value comes from, in a few words: its decision (D2), the request, a cited line,
 * a signed contract, or "assumed" (nobody decided it). The API's source, never a guess. */
export function paramSourceWords(source: Record<string, unknown>): string {
  if (typeof source.decision === "string") return source.decision;
  if ("request" in source) return "the request";
  if ("cite" in source) return "a cited line";
  if (typeof source.contract === "string") return source.contract;
  if ("assumed" in source) return "assumed";
  return "";
}
