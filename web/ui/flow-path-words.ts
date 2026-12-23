// The code path's words (DESIGN.md, The code path): every one built from code's fields (the API's
// `PathRow`, core/cr/flow_path.py), never a model's. Pure.
import { citeFile, linesText } from "./flow-rule";

export interface PathRowData {
  ref: string | null;
  name: string;
  file: string | null;
  lines: number[] | null;
  depth: number;
  called_at: number[];
  today: "entry" | "called" | "absent";
  after: "same" | "changed" | "new";
  changed_at: number[];
  takes: string[];
  defined: boolean;
  reads: string[];
  rule_steps: { today: number[]; after: number[] };
  formula_today?: string | null;
  formula_after?: string | null;
}

/** "a", "a and b", "a, b and c". */
export const andJoin = (items: readonly string[]) =>
  items.length < 2
    ? (items[0] ?? "")
    : `${items.slice(0, -1).join(", ")} and ${items.at(-1) ?? ""}`;

/** "L174 and L177". */
export const lineList = (lines: readonly number[]) => andJoin(lines.map((n) => `L${String(n)}`));

/** "Rule step 1", "Rule steps 2–4", "Rule steps 1, 3–4"; null with none. */
export function stepsLabel(steps: readonly number[]): string | null {
  const sorted = [...new Set(steps)].sort((a, b) => a - b);
  if (sorted.length === 0) return null;
  if (sorted.length === 1) return `Rule step ${String(sorted[0])}`;
  const runs: [number, number][] = [];
  for (const n of sorted) {
    const last = runs.at(-1);
    if (last && n === last[1] + 1) last[1] = n;
    else runs.push([n, n]);
  }
  const text = runs.map(([a, b]) => (a === b ? String(a) : `${String(a)}–${String(b)}`));
  return `Rule steps ${text.join(", ")}`;
}

/** Where the function lives: "lyrics.py L139–L151", or "Not in the code yet" for a new step the
 * draft calls but doesn't define; null for a line item. */
export function whereText(row: PathRowData): string | null {
  if (!row.defined) return "Not in the code yet";
  const file = row.file ? (citeFile(row.file) ?? row.file) : null;
  const lines = row.lines ? linesText(row.lines) : "";
  return [file, lines].filter(Boolean).join(" ") || null;
}

/** Today's cell. */
export function todayText(row: PathRowData): string {
  if (row.today === "entry") return "Where the path starts.";
  if (row.today === "absent") return "Doesn't exist today";
  return row.called_at.length
    ? `Called at ${lineList(row.called_at)}.`
    : "Called by the step above.";
}

/** The new steps a changed row's draft calls: the rows under it, one level down, that are new. */
export function newUnder(rows: readonly PathRowData[], index: number): PathRowData[] {
  const row = rows[index];
  if (!row) return [];
  const out: PathRowData[] = [];
  for (const next of rows.slice(index + 1)) {
    if (next.depth <= row.depth) break;
    if (next.depth === row.depth + 1 && next.after === "new") out.push(next);
  }
  return out;
}

/** A new step's sentence. */
export function newText(row: PathRowData): string {
  const at = row.called_at.length ? ` at ${lineList(row.called_at)}` : "";
  if (!row.defined)
    return `Called${at} by the draft, which doesn't define it: a developer writes it.`;
  const lines = row.changed_at.length ? ` at ${lineList(row.changed_at)}` : "";
  return `Added by the draft${lines}.`;
}
