// The generic Simulate tab's pure logic: the words for the runs and their agreement, each scenario's
// figures as shown, and the systems' source lines (Try your own's fields are in try-record.ts).
// Every figure is the API's, formatted (lib/numbers' formatValue); counts are counted from its rows.
// Nothing here computes one.
import { apart, formatOutput } from "@/lib/numbers";
import type { Agreement } from "@/ui/agreement-mark";
import type { CodeRun } from "@/ui/code-compare";
import type { SchemaRow } from "@/ui/schema-table";
import {
  agreementLabel,
  outputLabel,
  scenarioAgreement,
  schemaRows,
  withCommit,
} from "@/features/contract/helpers";
import type { Cell, CrSimulation, Draft, Proposed, Scenario, System } from "./schemas";
import { ownSim } from "./inherited";
import { codeRunTag } from "./two-runs";

/** The most records a CR keeps from Try your own (ADR 0012 §4). */
export const KEEP_CAP = 10;

type Scalar = boolean | number | string | null;
/** Which of a cell's outputs a column shows: today's or after's. */
type FromCell = (c: Cell) => Cell["to_be"] | undefined;
export interface Mark {
  agreement: Agreement;
  votes: number;
  ran: number;
}

export const isKept = (s: Pick<Scenario, "provenance">) => s.provenance.startsWith("kept");
/** A row read from a connected source: never copied into Try your own, since a kept record
 * reaches PROTOLAB's next frame and rows never reach a model (ADR 0012 §3a). */
export const isRead = (s: Pick<Scenario, "provenance">) => s.provenance.startsWith("connection:");
export const keptCount = (sim: CrSimulation) => sim.scenarios.filter(isKept).length;

/** "Run 1 · workhorse": the run's position and its model alias. */
export function runLabel(sim: CrSimulation, index: number): string {
  const run = sim.runs[index];
  return `Run ${String(index + 1)}${run ? ` · ${run.model}` : ""}`;
}

/** The API says this simulation didn't hold (`held.held` false): its card shows, never its results. */
const unheld = (sim: CrSimulation | null) => sim?.held?.held === false;

/** Which state the tab is in, and the results it shows. An accepted action whose run hasn't started
 * (`queued`) reads as running, over the last ok run; so does a running row. A failed run shows the
 * last ok run, stale; no logic found shows none. `unheld`: the results shown didn't hold. */
export function phaseOf(read: {
  sim: CrSimulation;
  lastOk: CrSimulation | null;
  queued: { stalled: boolean } | null;
}) {
  const { sim, lastOk, queued } = read;
  if (queued) return { running: true, failed: false, shown: lastOk, unheld: unheld(lastOk) };
  // Both runs finished and the evaluator scores (§12.15): still running, its own results on show.
  if (sim.phase === "evaluating")
    return { running: true, failed: false, shown: sim, unheld: false };
  const running = sim.state === "running";
  const failed = sim.state === "error" || sim.state === "schema_invalid";
  // After a failed run, only that run's error shows: an older run that didn't hold is an error of
  // its own, and Timeline keeps it. Older results that held stay, marked stale.
  const prior = failed && unheld(lastOk) ? null : lastOk;
  const shown = sim.state === "ok" ? sim : running || failed ? prior : null;
  return { running, failed, shown, unheld: unheld(shown) };
}

/** Where Keep and Remove are allowed: in business review, and while a contract is in sign-off
 * (core/cr/keep.py refuses every other status with a 409). */
const KEEPS = new Set(["in_business_review", "awaiting_approvals"]);
export const keepsIn = (status: string) => KEEPS.has(status);

/** The run summary's headline: how many runs, then how many of the request's own scenarios they agree
 * on (a signed contract's are counted in their card), or which run didn't finish. */
export function headline(sim: CrSimulation): string {
  const k = sim.runs.length;
  const ran = `PROTOLAB ran ${String(k)} ${k === 1 ? "time" : "times"}`;
  const failed = sim.runs.flatMap((r, i) => (r.ok ? [] : [i + 1]));
  if (failed.length === 1) return `${ran} · run ${String(failed[0])} didn't run everywhere`;
  if (failed.length > 1) return `${ran} · ${String(failed.length)} runs didn't run everywhere`;
  const marks = [...scenarioAgreement(ownSim(sim)).values()];
  const agreed = marks.filter((m) => m.agreement === "agreed").length;
  return `${ran} · results agree on ${String(agreed)} of ${String(marks.length)} scenarios`;
}

/** The tally under the headline, one agreement mark per kind present. */
export function tallyItems(sim: CrSimulation): { agreement: Agreement; label: string }[] {
  const k = sim.runs.length;
  const marks = [...scenarioAgreement(ownSim(sim)).values()];
  const of = (a: Agreement) => marks.filter((m) => m.agreement === a);
  const out: { agreement: Agreement; label: string }[] = [];
  const agreed = of("agreed").length;
  if (agreed)
    out.push({ agreement: "agreed", label: `${String(agreed)} agree ${String(k)}/${String(k)}` });
  const partial = of("partial").length;
  if (partial)
    out.push({
      agreement: "partial",
      label: `${String(partial)} agree among the runs that finished`,
    });
  const majority = of("majority");
  const first = majority[0];
  if (first)
    out.push({
      agreement: "majority",
      label: `${String(majority.length)} by majority ${String(first.votes)}/${String(k)}`,
    });
  const split = of("disagree").length;
  if (split)
    out.push({
      agreement: "disagree",
      label: `${String(split)} the runs disagree on${sim.asked.length ? "" : ", left out of the contract"}`,
    });
  return out;
}

/** "SIM-0007 · 132 sandbox calls"; its time follows, relative (DESIGN.md, the Relative Time Rule). */
export const footerLine = (sim: CrSimulation) =>
  `${sim.id} · ${String(sim.sandbox_calls)} sandbox ${sim.sandbox_calls === 1 ? "call" : "calls"}`;

/** What a run that didn't run everywhere refused or failed on, in words. */
export const failureWords = (failures: string[]) =>
  failures.length ? failures.join(", ").replaceAll("_", " ") : "it stopped early";

// -- a scenario's figures (also a tried record's) -------------------------------------------------

export interface Shown {
  /** The system's label, or null when every system shows the same figure. */
  system: string | null;
  /** The output in words ("Safety stock units"), when the simulation declares more than one. */
  label?: string;
  text: string;
  /** A text figure (an enum's or a str's code) wraps inside its column; a number, money or a date
   * never splits (CR-1061, 23 Nov). */
  wraps?: boolean;
  /** The unrounded value with its unit, only when `text` is rounded (formatFigure). */
  exact?: string;
}

export interface Figures {
  today: Shown[];
  after: Shown[];
  unchanged: boolean;
  mark: Mark | undefined;
  why: string | undefined;
}

const labelOf = (sim: CrSimulation, system: string) =>
  sim.systems.find((s) => s.id === system)?.label ?? system;

const specOf = (sim: CrSimulation, name: string) => sim.outputs.find((o) => o.name === name);

/** The declared output names, in order; [""] with none, so a figure still reads "–". */
const namesOf = (sim: CrSimulation) => (sim.outputs.length ? sim.outputs.map((o) => o.name) : [""]);

type Outputs = Record<string, Scalar> | null | undefined;

/** One output's figure as shown (rounded, its exact value kept). */
/** One output's figure from a call's outputs (each record's own currency where the output names one;
 * as written where code rounded it by a declared rule), rounded for display, its exact value kept. */
const figureOf = (sim: CrSimulation, outputs: Outputs, name: string) =>
  formatOutput(name, outputs, specOf(sim, name));

/** Outputs as shown in a line: the one figure alone, or every declared output named, in order:
 * "Std dev demand during lt 0.0183 units · Safety stock units 1". Against another run's outputs,
 * a figure that rounds like the other's while it differs reads exact (lib/numbers' apart). */
function outputsText(sim: CrSimulation, outputs: Outputs, against?: Outputs) {
  const names = namesOf(sim);
  const one = (n: string) =>
    apart([figureOf(sim, outputs, n), ...(against ? [figureOf(sim, against, n)] : [])])[0]?.text ??
    "–";
  if (names.length === 1) return one(names[0] ?? "");
  return names.map((n) => `${outputLabel(n)} ${one(n)}`).join(" · ");
}

/** The scenario's cells in the order the API lists its systems. */
export function cellsOf(sim: CrSimulation, cells: Cell[], scenario: string): Cell[] {
  const mine = cells.filter((c) => c.scenario === scenario);
  const order = (c: Cell) => sim.systems.findIndex((s) => s.id === c.system);
  return mine.sort((a, b) => order(a) - order(b));
}

/** Text, not a figure: a string with a letter in it (money, numbers and dates have none). */
const isText = (value: Scalar | undefined) => typeof value === "string" && /\p{L}/u.test(value);

/** One output's figure per system, collapsed to one when every system shows the same. */
function collapse(sim: CrSimulation, cells: Cell[], [name, pick]: [string, FromCell]): Shown[] {
  const label = sim.outputs.length > 1 ? { label: outputLabel(name) } : {};
  const shown = cells.map((c) => ({
    system: labelOf(sim, c.system),
    ...label,
    ...figureOf(sim, pick(c), name),
    wraps: isText(pick(c)?.[name]),
  }));
  // Same by the exact value, so two systems that only round alike still show apart, and read apart.
  const key = (s: Shown) => s.exact ?? s.text;
  const same = shown.every((s) => key(s) === (shown[0] && key(shown[0])));
  return same && shown[0] ? [{ ...shown[0], system: null }] : apart(shown);
}

/** Why the runs differ on the worst cell, from its dissent: "Run 3 gave $18,220.00 for IQ Revenue
 * Plan" (every output named when there are several, as outputsText), "No two runs agree for ERPNext", "2 of 3 ran for ERPNext". */
export function whyOf(sim: CrSimulation, cell: Cell | undefined, mark: Mark | undefined) {
  if (!cell || !mark || mark.agreement === "agreed") return undefined;
  const label = labelOf(sim, cell.system);
  if (mark.agreement === "partial")
    return `${String(mark.ran)} of ${String(sim.runs.length)} ran for ${label}`;
  if (mark.agreement === "disagree") return `No two runs agree for ${label}`;
  return (cell.dissent ?? [])
    .map((d) => `Run ${String(d.run)} gave ${outputsText(sim, d.to_be, cell.to_be)} for ${label}`)
    .join("; ");
}

const RANK: Record<Agreement, number> = { agreed: 0, partial: 1, majority: 2, disagree: 3 };

/** The cell whose mark is the scenario's (its worst). */
function worst(sim: CrSimulation, cells: Cell[]): Cell | undefined {
  const k = sim.runs.length;
  const rank = (c: Cell) =>
    RANK[c.agreement === "agreed" && (c.ran ?? k) < k ? "partial" : c.agreement];
  return [...cells].sort((a, b) => rank(b) - rank(a))[0];
}

/** Whether any output moves from today to after on the scenario's cells, on any system: every
 * output, not only the one the row shows (CR-1062's R2-04 moved only its balance check).
 * Note: exact equality of the API's values, where check 5 uses a material test (a cent, half a
 * percent); a per-scenario `changed` from the API replaces this if the two ever disagree on screen. */
export function changes(sim: CrSimulation, cells: Cell[], scenario: string): boolean {
  return cells.some(
    (c) =>
      c.scenario === scenario &&
      c.as_is != null &&
      c.to_be != null &&
      sim.outputs.some((o) => c.to_be?.[o.name] !== c.as_is?.[o.name]),
  );
}

/** Columns compared side by side (Today and After, Signed and After): for each output, `apart` over
 * every column's figures at once, so an output that moved never reads the same in both. */
export function apartColumns(...columns: Shown[][]): Shown[][] {
  const out = columns.map((col) => [...col]);
  const outputs = new Set(columns.flat().map((s) => s.label ?? ""));
  for (const label of outputs) {
    const at = out.flatMap((col, i) =>
      col.flatMap((s, j) => ((s.label ?? "") === label ? [[i, j] as const] : [])),
    );
    const shown = apart(at.map(([i, j]) => out[i]?.[j] as Shown));
    at.forEach(([i, j], k) => {
      const col = out[i];
      const s = shown[k];
      if (col && s) col[j] = s;
    });
  }
  return out;
}

/** A scenario's (or a tried record's) figures: today and after, every declared output in order
 * (named when there's more than one), per system only when they differ; an output that moved by
 * less than the rounding reads exact in both. */
export function figures(sim: CrSimulation, cells: Cell[], scenario: string): Figures {
  const mine = cellsOf(sim, cells, scenario);
  const names = namesOf(sim);
  const mark = scenarioAgreement({ ...sim, cells: mine }).get(scenario);
  const [today = [], after = []] = apartColumns(
    names.flatMap((n) => collapse(sim, mine, [n, (c) => c.as_is])),
    names.flatMap((n) => collapse(sim, mine, [n, (c) => c.to_be])),
  );
  return {
    today,
    after,
    unchanged: mine.length > 0 && !changes(sim, mine, scenario),
    mark,
    why: whyOf(sim, worst(sim, mine), mark),
  };
}

/** The mark's words, "3/3 agree" and so on, for this simulation's runs. */
export const markLabel = (sim: CrSimulation, mark: Mark) => agreementLabel(mark, sim.runs.length);

/** "After" on a change; on a what-if (PROTOLAB 0.7.1's `no_change`, CR-1065) the after is the
 * what-if applied, not a change to make, so the label says so. */
export const afterLabel = (sim: CrSimulation) => (sim.no_change ? "With the what-if" : "After");

/** "after the change", or "with the what-if" on a what-if. */
export const afterWords = (sim: CrSimulation) =>
  sim.no_change ? "with the what-if" : "after the change";

/** What a tried record did, said politely: "Ran Y1 in the sandbox: after the change $13,750.00, 3/3
 * agree."; with several outputs each is named: "…after the change Net total $11,500.50, Discount
 * $500.00, 3/3 agree." */
export function triedWords(sim: CrSimulation, t: { n: string; cells: Cell[] }): string {
  const f = figures(sim, t.cells, t.cells[0]?.scenario ?? "");
  const after = f.after.map((a) => (a.label ? `${a.label} ${a.text}` : a.text)).join(", ");
  const mark = f.mark ? `, ${markLabel(sim, f.mark)}` : "";
  return `Ran ${t.n} in the sandbox: ${afterWords(sim)} ${after}${mark}.`;
}

/** Each run's figure for one cell (Show runs), exact (unrounded) so runs that differ never read
 * alike and a keyboard reaches every digit: a dissenting run's own, a run that didn't run everywhere
 * as "didn't run", else the shown figure. `# Note:` which run missed a cell is known per run, not
 * per cell (gap G1), so a partial cell marks the runs that didn't run everywhere. */
export function runValues(sim: CrSimulation, cell: Cell): string[] {
  const k = sim.runs.length;
  // The first output alone: its table's caption names it ("S7: Net total after the change").
  const name = sim.outputs[0]?.name ?? "";
  const one = (o: Outputs) => {
    const f = figureOf(sim, o, name);
    return f.exact ?? f.text;
  };
  return sim.runs.map((run, i) => {
    const own = cell.dissent?.find((d) => d.run === i + 1); // runs are 1-based
    if (own) return one(own.to_be);
    if (!run.ok && (cell.ran ?? k) < k) return "didn't run";
    return one(cell.to_be);
  });
}

/** The labels a scenario exercises that LOGIQ asked about. */
export const askedFor = (sim: CrSimulation, s: Scenario) =>
  s.exercises.filter((l) => sim.asked.includes(l));

// -- systems --------------------------------------------------------------------------------------

/** `…/pricing_rule/pricing_rule.py`: the last two segments, directory-first truncation. */
export function shortPath(path: string): string {
  const parts = path.split("/");
  return parts.length > 2 ? `…/${parts.slice(-2).join("/")}` : path;
}

const KIND_SOURCE: Record<System["kind"], string> = {
  code: "code",
  planning: "formulas",
  database: "schema",
};

/** "…/pricing_rule/pricing_rule.py L412–L447 @ a41c9e2", "IQ Revenue Plan · REV01 · Net Price ·
 * formulas as of 3 days ago", or "schema @ 15:20" with no source; its hover is commitTitle's. */
export function sourceLine(system: System): string {
  const src = system.sources?.[0];
  if (!src) return withCommit(KIND_SOURCE[system.kind], system.commit);
  if (system.kind === "planning")
    return withCommit(`${src.path.split("/").join(" · ")} · formulas`, system.commit);
  const end = src.start_line + src.text.split("\n").length - 1;
  return withCommit(
    `${shortPath(src.path)} L${String(src.start_line)}–L${String(end)}`,
    system.commit,
  );
}

/** The lines the system's today and after lines cite in one source. */
export function citedLines(system: System, ref: string): number[] {
  const lines = [...(system.today ?? []), ...(system.after ?? [])].flatMap((l) =>
    (l.cites ?? []).filter((c) => c.ref === ref).flatMap((c) => c.lines),
  );
  return [...new Set(lines)];
}

/** "model" or "schema" when the proposed structure puts objects in this system. */
export function needOf(system: System, proposed: Proposed[]): "model" | "schema" | null {
  const has = proposed.some((p) => p.system === system.id && p.objects.length > 0);
  if (!has) return null;
  return system.kind === "planning" ? "model" : "schema";
}

type RunDraft = NonNullable<CrSimulation["runs"][number]["code"][number]["draft"]>;

/** Each run's generated code for one system, for the code compare, with the change it drafted. */
export function codeRuns(
  sim: CrSimulation,
  system: string,
): (CodeRun & { index: number; draft: RunDraft | null; failures: string[] })[] {
  return sim.runs.flatMap((run, i) => {
    const code = run.code.find((c) => c.system === system);
    if (!code) return [];
    const sets = i === sim.canonical ? " · sets the figures" : codeRunTag(sim, system, i + 1);
    return [
      {
        index: i,
        label: `Run ${String(i + 1)}${sets}`,
        today: code.as_is,
        after: code.to_be,
        hash: run.code_hash,
        draft: code.draft ?? null,
        failures: run.failures,
      },
    ];
  });
}

const STRUCTURE: Partial<Record<Draft["kind"], string>> = {
  db_schema: "DDL",
  planning_model: "model change",
};

/** The drafts code renders from the proposed structure (G5): each system's DDL or model change. */
export function structureDrafts(sim: CrSimulation) {
  return sim.systems.flatMap((s) =>
    s.drafts.flatMap((d) => {
      const word = STRUCTURE[d.kind];
      return word
        ? [{ key: `${s.id}:${d.kind}:${d.target}`, word, label: s.label, changes: d.changes }]
        : [];
    }),
  );
}

/** The proposed structure's rows for one system, each with whether the runs agreed on it. */
export function proposedRows(sim: CrSimulation, p: Proposed): SchemaRow[] {
  const system = sim.systems.find((s) => s.id === p.system);
  const k = String(sim.runs.length);
  const agreement =
    system?.structure === "agreed"
      ? { agreement: "agreed" as const, label: `${k}/${k} agree` }
      : system?.structure === "disagree"
        ? { agreement: "disagree" as const, label: "Runs disagree" }
        : undefined;
  return schemaRows(p.objects, system?.label ?? p.system).map((r) => ({ ...r, agreement }));
}
