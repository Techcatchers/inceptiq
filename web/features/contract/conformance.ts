// Conformance's words: each cell's label, each system's counts and status line, the to-fix list and
// the evidence text. Counted from the API's cells; the statuses and figures are the API's.
import type { ReactNode } from "react";
import type { MatrixCell, MatrixColumn, MatrixRow } from "@/ui/conformance-matrix";
import {
  atCommit,
  outputLabel,
  outputNames,
  outputExact,
  scenarioTitle,
  sourceLabel,
  sourceTitle,
} from "./helpers";
import type { ConformanceCell, Contract, ContractSystem, CrSimulation } from "./schemas";

export interface Counts {
  pass: number;
  fail: number;
  waits: number;
  notRun: number;
  total: number;
}

/** "the model change" for planning, "the schema change" for a database, else "the change". */
const changeWord = (kind: ContractSystem["kind"]) =>
  kind === "planning"
    ? "the model change"
    : kind === "database"
      ? "the schema change"
      : "the change";

/** Counted over the cells still checked here: a replaced system's are checked in the contract that
 * replaced it (ADR 0015 §6). */
export function countsOf(all: readonly ConformanceCell[]): Counts {
  const cells = all.filter((c) => c.reason !== "replaced");
  const n = (status: ConformanceCell["status"]) => cells.filter((c) => c.status === status).length;
  return {
    pass: n("pass"),
    fail: n("fail"),
    waits: n("waits_structure"),
    notRun: n("not_run"),
    total: cells.length,
  };
}

export const cellsOf = (contract: Contract, system: string) =>
  contract.conformance?.cells.filter((c) => c.system === system) ?? [];

const sameValue = (a: unknown, b: unknown) =>
  a === b || (a !== null && b !== null && a !== "" && b !== "" && Number(a) === Number(b));

/** The outputs where today's figure isn't the contract's, by label: what a fail is about. A
 * scenario's decisions are what it exercises, not what broke (CR-1055 listed D1 to D5 for one
 * output). */
export function differing(cell: ConformanceCell): string[] {
  if (!cell.as_is || !cell.to_be) return [];
  const { as_is: today, to_be: expected } = cell;
  return Object.keys(expected)
    .filter((name) => !sameValue(today[name], expected[name]))
    .map(outputLabel);
}

/** What a fail breaks: its decisions, or that a proposed object exists but differs (act 6). */
const breaksOf = (cell: ConformanceCell) =>
  cell.breaks.length ? cell.breaks : cell.diff?.length ? ["structure differs"] : [];

/** The matrix cell: Pass, "Fail · Included in view", "Not checked · needs the model change first". */
export function matrixCell(cell: ConformanceCell, kind: ContractSystem["kind"]): MatrixCell {
  if (cell.status === "pass") return { status: "pass", label: "Pass" };
  if (cell.status === "fail") {
    const outputs = differing(cell);
    const breaks = outputs.length ? outputs : breaksOf(cell);
    return { status: "fail", label: breaks.length ? `Fail · ${breaks.join(", ")}` : "Fail" };
  }
  if (cell.status === "waits_structure")
    return { status: "waits", label: `Not checked · needs ${changeWord(kind)} first` };
  if (cell.reason === "replaced") return { status: "replaced", label: "Replaced" };
  return {
    status: "not_run",
    label: cell.reason === "refs_gone" ? "Not checked · what it cites is gone" : "Not checked",
  };
}

/** "ERPNext is checked in CR-1061", per replaced system: the title's and footer's tail. */
function replacedTail(contract: Contract): string {
  return contract.replaced_by
    .map((r) => `${labelOf(contract, r.system)} is checked in ${r.cr}`)
    .map((t) => ` · ${t}`)
    .join("");
}

/** A touched row's status: "4 of 10 pass · 6 need the model change first"; before any run, why. */
export function statusLine(contract: Contract, system: ContractSystem): string {
  if (!contract.conformance) return "Not run yet: runs once every signature is in";
  const c = countsOf(cellsOf(contract, system.id));
  if (c.total === 0) return "No matrix column of its own";
  const parts = [`${String(c.pass)} of ${String(c.total)} pass`];
  if (c.fail) parts.push(`${String(c.fail)} fail`);
  if (c.waits) parts.push(`${String(c.waits)} need ${changeWord(system.kind)} first`);
  if (c.notRun) parts.push(`${String(c.notRun)} not checked`);
  return parts.join(" · ");
}

/** The footer's tail per replaced system: " · ERPNext's cells aren't run here". */
export const notRunHere = (contract: Contract) =>
  contract.replaced_by
    .map((r) => ` · ${labelOf(contract, r.system)}'s cells aren't run here`)
    .join("");

/** "8 of 20 pass · 6 not checked", or null before a run. */
export function totalsLine(contract: Contract): string | null {
  if (!contract.conformance) return null;
  const c = countsOf(contract.conformance.cells);
  const unchecked = c.waits + c.notRun;
  const tail = unchecked ? ` · ${String(unchecked)} not checked` : "";
  return `${String(c.pass)} of ${String(c.total)} pass${tail}${replacedTail(contract)}`;
}

/** The tab's figure: "8/20", or "–" before a run. */
export function tabFigure(contract: Contract): string {
  if (!contract.conformance) return "–";
  const c = countsOf(contract.conformance.cells);
  return `${String(c.pass)}/${String(c.total)}`;
}

/** Per system that has work left: its fails grouped by the decisions they break ("D1 on S1, S3 ·
 * cap on S5"), and its cells waiting on new structure with the objects named. */
export function fixList(contract: Contract) {
  return contract.systems.flatMap((system) => {
    const cells = cellsOf(contract, system.id);
    const c = countsOf(cells);
    if (!c.fail && !c.waits) return [];
    const byBreak = new Map<string, string[]>();
    for (const cell of cells.filter((x) => x.status === "fail"))
      for (const label of breaksOf(cell).length ? breaksOf(cell) : ["?"])
        byBreak.set(label, [...(byBreak.get(label) ?? []), cell.scenario]);
    const fails = [...byBreak].map(([label, ids]) => `${label} on ${ids.join(", ")}`).join(" · ");
    const objects = [...new Set(cells.flatMap((x) => x.waits_for ?? []))];
    const waits = c.waits
      ? `${String(c.waits)} not checked: they need ${changeWord(system.kind)} first${objects.length ? ` (${objects.join(", ")})` : ""}`
      : null;
    return [{ system, fail: c.fail, fails, waits }];
  });
}

/** What the waiting cells wait for: "the model change" when they're all planning, and so on. */
function waitWord(contract: Contract): string {
  const kinds = new Set(
    (contract.conformance?.cells ?? [])
      .filter((x) => x.status === "waits_structure")
      .map((x) => contract.systems.find((sys) => sys.id === x.system)?.kind),
  );
  const [only] = kinds;
  return kinds.size === 1 && only ? changeWord(only) : "new structure";
}

/** The focus card's headline for a signed contract: "6 checks to fix · 6 wait for the model
 * change", or that every check passes. */
export function fixHeadline(contract: Contract): string {
  const c = countsOf(contract.conformance?.cells ?? []);
  const parts: string[] = [];
  if (c.fail) parts.push(`${String(c.fail)} ${c.fail === 1 ? "check" : "checks"} to fix`);
  if (c.waits) parts.push(`${String(c.waits)} wait for ${waitWord(contract)}`);
  if (parts.length) return parts.join(" · ");
  return c.notRun ? `${String(c.notRun)} not checked` : "Every check passes";
}

interface Step {
  label?: unknown;
  value?: unknown;
}

const isSteps = (trace: unknown): trace is Step[] =>
  Array.isArray(trace) && trace.every((s) => typeof s === "object" && s !== null);

const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));

/** A trace as one line: "earlier 3 → disc 214.00 → net 4066.00"; anything else as JSON. */
export function traceText(trace: unknown): string | null {
  if (trace === undefined || trace === null) return null;
  if (!isSteps(trace)) return show(trace);
  return trace.map((s) => `${show(s.label)} ${show(s.value)}`).join(" → ");
}

const roleWord = (s: ContractSystem) =>
  s.roles.includes("change_target")
    ? "change target"
    : s.roles.includes("consumer")
      ? "consumer · expected to match"
      : null;

/** The matrix's columns: each system with cells, titled with its role and source. */
export function matrixColumns(contract: Contract): MatrixColumn[] {
  return contract.systems
    .filter((s) => cellsOf(contract, s.id).length > 0)
    .map((s) => ({
      id: s.id,
      title: s.label,
      sub: [roleWord(s), sourceLabel(s.source)].filter(Boolean).join(" · "),
      subTitle: sourceTitle(s.source),
    }));
}

/** The matrix's rows: each scenario in the contract with its expected figure and its cells, then each
 * left-out scenario, whose row `leftOut` renders. */
export function matrixRows(
  contract: Contract,
  sim: CrSimulation | undefined,
  leftOut: (scenario: string) => ReactNode,
): MatrixRow[] {
  const [first] = outputNames(contract, sim);
  const kept = contract.outcomes.map((o) => ({
    id: o.scenario,
    title: scenarioTitle(o.scenario, sim),
    sub:
      first && first in o.outputs ? `expected ${outputExact(first, o.outputs, sim, contract)}` : "",
    cells: Object.fromEntries(
      contract.systems.map((s) => {
        const cell = cellsOf(contract, s.id).find((c) => c.scenario === o.scenario);
        const by = contract.replaced_by.find((r) => r.system === s.id);
        const shown = cell && matrixCell(cell, s.kind);
        return [
          s.id,
          shown?.status === "replaced" && by
            ? { ...shown, hint: `by ${by.cr} v${String(by.version)}, not checked here` }
            : shown,
        ];
      }),
    ),
  }));
  const left = contract.excluded.map((x) => ({
    id: x.scenario,
    title: scenarioTitle(x.scenario, sim),
    sub: "left out of the contract",
    cells: {},
    leftOut: leftOut(x.scenario),
  }));
  return [...kept, ...left];
}

const labelOf = (contract: Contract, id: string) =>
  contract.systems.find((s) => s.id === id)?.label ?? id;

/** While act 6 re-derives (ADR 0012 §6, step 5): "Reading ERPNext at b72e0d1…" per system. */
export const readingLines = (contract: Contract) =>
  (contract.conformance?.rederiving ?? []).map(
    (r) => `Reading ${labelOf(contract, r.system)} ${atCommit(r.commit)}…`,
  );

const rederivedFor = (contract: Contract, system: string) =>
  contract.conformance?.rederived?.filter((r) => r.system === system) ?? [];

/** Once a 202's re-derivations are done, per system it queued: "ERPNext re-derived at b72e0d1" when
 * the system has more re-derivations than when queued (at the commit stored, which a sync may have
 * moved past the one queued, or back to an earlier one), else that it wasn't re-read (a failed sync or
 * provider stores nothing; the next Run checks queues it again). */
export function rederivedLines(queued: Contract, now: Contract) {
  return (queued.conformance?.rederiving ?? []).map(({ system }) => {
    const all = rederivedFor(now, system);
    const last = all.at(-1);
    return last && all.length > rederivedFor(queued, system).length
      ? { reread: true, line: `${labelOf(now, system)} re-derived ${atCommit(last.commit)}` }
      : {
          reread: false,
          line: `${labelOf(now, system)} wasn't re-read: run checks again to retry`,
        };
  });
}
