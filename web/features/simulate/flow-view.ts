// How the change flows' words and inputs, shared by
// Simulate and the Contract page: the picked run's label, each view's lede, the assumed params a step
// rests on, and the view in the URL (&flow=code; absent, or an old &flow=today, is The rule). Pure.
import { andList } from "@/features/requests/question-words";
import type { FlowLede as Lede, FlowView } from "@/ui/flow-card";
import type { Line, SystemPath } from "./schemas";

export const viewOf = (param: string | null): FlowView => (param === "code" ? "code" : "rule");

interface RunsLike {
  canonical: number | null;
  runs: { picked_for?: string[] }[];
}

/** The run whose words and figures show: "run 1" (two-run rows: the run each system was picked
 * from), "each system's picked run" when they differ. */
export function pickedRun(sim: RunsLike | null | undefined, systems: readonly string[]): string {
  if (!sim) return "the picked run";
  const picked = systems.flatMap((s) => {
    const i = sim.runs.findIndex((r) => r.picked_for?.includes(s));
    return i < 0 ? [] : [i + 1];
  });
  const runs = [...new Set(picked)];
  if (runs.length === 1) return `run ${String(runs[0])}`;
  if (runs.length > 1) return "each system's picked run";
  return sim.canonical === null ? "the picked run" : `run ${String(sim.canonical + 1)}`;
}

/** The file a system's lines cite, as the index holds it ("lyrics_extractor/lyrics.py"). */
function citedPath(lines: readonly Line[]): string | null {
  const ref = lines.flatMap((l) => l.cites ?? []).find((c) => c.lines.length > 0)?.ref;
  const path = ref?.split("#")[0];
  return path?.includes("/") ? path : null;
}

/** The rule's lede: whose words, and where the line numbers are. */
export function ruleLede(
  run: string,
  systems: readonly { label: string; today: Line[]; after: Line[] }[],
): Lede {
  const lead =
    "What the request does, step by step, today and after the change, with the decision each step rests on.";
  const words = `In ${run}'s words for the code it ran in ${andList(systems.map((s) => s.label))}`;
  const paths = [...new Set(systems.flatMap((s) => citedPath([...s.today, ...s.after]) ?? []))];
  const [path] = paths;
  if (paths.length === 1 && path)
    return { text: `${lead} ${words}; line numbers are in `, code: path, tail: "." };
  if (paths.length > 1)
    return {
      text: `${lead} ${words}; line numbers are in each system's cited file.`,
      code: null,
      tail: "",
    };
  return { text: `${lead} ${words}.`, code: null, tail: "" };
}

/** The code path's lede: the commit it's from, and whose draft. */
export function codeLede(run: string, paths: readonly SystemPath[]): Lede {
  const lead =
    "Where the change lands: the functions in the order they're called, today and after, and where the draft goes.";
  const commits = [...new Set(paths.map((p) => p.commit))];
  const [commit] = commits;
  if (commits.length === 1 && commit)
    return { text: `${lead} From the code index at `, code: commit, tail: ` and ${run}'s draft.` };
  return {
    text: `${lead} From the code index at each system's commit, and ${run}'s draft.`,
    code: null,
    tail: "",
  };
}

interface ParamLike {
  name: string;
  value: unknown;
  source: Record<string, unknown>;
}

/** A param nobody decided: its value assumed by PROTOLAB (the API's `Assumed` source). */
export const isAssumed = (p: ParamLike) => "assumed" in p.source;

/** A param's name in words: `which_countries` reads "which countries". */
export const paramWords = (name: string) => name.replaceAll("_", " ").trim();

/** A param's value in words, as the frame holds it. */
export function valueWords(value: unknown): string {
  if (Array.isArray(value)) return andList(value.map((v) => String(v)));
  if (value === null || value === undefined) return "Not set";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return typeof value === "string" || typeof value === "number"
    ? String(value)
    : JSON.stringify(value);
}

/** The scenarios that exercise a param or decision, by `exercises`. */
export const exercising = (
  scenarios: readonly { id: string; exercises?: string[] }[],
  name: string,
) => scenarios.filter((s) => s.exercises?.includes(name)).map((s) => s.id);
