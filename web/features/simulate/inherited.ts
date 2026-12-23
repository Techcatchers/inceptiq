// Inherited cases on Simulate (ADR 0015 §4; the approved change-this design, screen 13):
// the signed scenarios PROTOLAB ran again, grouped by the contract version they came from, in the
// design's order (changed, the not explained first; the same; then any with no figure), with the
// cases left out. The results (`same`, `changed`, `explained_by`) and the reasons are the API's;
// this file only groups, counts and words them.
import { formatOutput } from "@/lib/numbers";
import { outputLabel } from "@/features/contract/helpers";
import type { Shown } from "./helpers";
import type { CrSimulation, Scenario } from "./schemas";

export type Inherited = NonNullable<Scenario["inherited"]>;
export type InheritedScenario = Scenario & { inherited: Inherited };
export type LeftOut = CrSimulation["inherited_left_out"][number];

/** A signed scenario run again, as the API marks one. */
const isInherited = (s: Scenario): s is InheritedScenario =>
  s.by === "inherited" && Boolean(s.inherited);

/** The request's own scenarios: the inherited ones show, and are counted, only in their own card. */
export const ownScenarios = (sim: CrSimulation) => sim.scenarios.filter((s) => !isInherited(s));

/** The simulation with only the request's own scenarios and their cells, for its counts (the run
 * summary's headline and tally, the Approve card's left-out note), so nothing counts twice. */
export function ownSim(sim: CrSimulation): CrSimulation {
  const mine = new Set(ownScenarios(sim).map((s) => s.id));
  return {
    ...sim,
    scenarios: sim.scenarios.filter((s) => mine.has(s.id)),
    cells: sim.cells.filter((c) => mine.has(c.scenario)),
  };
}

/** "CR-1042's contract v2". */
export const contractName = (cr: string, version: number) => `${cr}'s contract v${String(version)}`;

export interface Baseline {
  cr: string;
  version: number;
  /** The card's anchor, for "See them". */
  anchor: string;
  name: string;
  /** The systems its cases ran on ("ERPNext"), from `baselines`. */
  systems: string[];
  /** The departments that signed it; empty when its requester approved it alone. */
  signedBy: string[];
  /** Changed and not explained by any decision or value of this request: the one amber row. */
  unexplained: InheritedScenario[];
  explained: InheritedScenario[];
  same: InheritedScenario[];
  /** No system had a figure for it (a split or a failed call): not compared. */
  open: InheritedScenario[];
  leftOut: LeftOut[];
}

function empty(cr: string, version: number): Baseline {
  const b = { cr, version, anchor: `inherited-${cr}-v${String(version)}` };
  const lists = { unexplained: [], explained: [], same: [], open: [], leftOut: [] };
  return { ...b, name: contractName(cr, version), systems: [], signedBy: [], ...lists };
}

export const casesOf = (b: Baseline) => [...b.unexplained, ...b.explained, ...b.same, ...b.open];
export const changedOf = (b: Baseline) => [...b.unexplained, ...b.explained];

function place(b: Baseline, s: InheritedScenario) {
  const { result, explained_by } = s.inherited;
  if (result === "same") b.same.push(s);
  else if (result === null) b.open.push(s);
  else if (explained_by.length) b.explained.push(s);
  else b.unexplained.push(s);
}

/** One entry per baseline version, in the API's order (`baselines`, newest first), with the systems
 * and signers `baselines` names, then its cases and the ones left out. */
export function baselinesOf(sim: CrSimulation): Baseline[] {
  const out = new Map<string, Baseline>();
  const at = (cr: string, version: number) => {
    const key = `${cr}:${String(version)}`;
    const b = out.get(key) ?? empty(cr, version);
    out.set(key, b);
    return b;
  };
  for (const x of sim.baselines) {
    const b = at(x.cr, x.version);
    if (!b.systems.includes(x.system_label)) b.systems.push(x.system_label);
    b.signedBy = [...new Set([...b.signedBy, ...x.signed_by])];
  }
  for (const s of sim.scenarios.filter(isInherited))
    place(at(s.inherited.cr, s.inherited.version), s);
  for (const x of sim.inherited_left_out) at(x.cr, x.version).leftOut.push(x);
  return [...out.values()].filter((b) => casesOf(b).length + b.leftOut.length > 0);
}

const n = (count: number, one: string, many: string) =>
  `${String(count)} ${count === 1 ? one : many}`;

/** The run summary's line: "8 cases from CR-1042's contract v2:" then "5 the same, 3 changed, and 1
 * of those not explained by this request's decisions · 1 left out". */
export function summaryLine(b: Baseline): { lead: string; rest: string } {
  const cases = casesOf(b).length;
  const changed = changedOf(b).length;
  const parts = [
    b.same.length > 0 && `${String(b.same.length)} the same`,
    changed > 0 &&
      `${String(changed)} changed${
        b.unexplained.length
          ? `, and ${String(b.unexplained.length)} of those not explained by this request's decisions`
          : ""
      }`,
    b.open.length > 0 && `${String(b.open.length)} not compared`,
  ].filter(Boolean);
  const left = b.leftOut.length ? `${String(b.leftOut.length)} left out` : "";
  const rest = [parts.join(", "), left].filter(Boolean).join(" · ");
  return {
    lead: cases ? `${n(cases, "case", "cases")} from ${b.name}:` : `From ${b.name}:`,
    rest,
  };
}

/** The card's tally, the exception first; zero counts are dropped. */
export function tallyOf(b: Baseline) {
  return [
    { kind: "unexplained" as const, count: b.unexplained.length, words: "not explained" },
    { kind: "explained" as const, count: b.explained.length, words: "changed, explained" },
    { kind: "same" as const, count: b.same.length, words: "the same" },
    { kind: "open" as const, count: b.open.length, words: "not compared" },
    { kind: "left" as const, count: b.leftOut.length, words: "left out" },
  ].filter((t) => t.count > 0);
}

/** Why a signed case didn't run (core/cr/prototype/inherited.py `_fit`): a moved field is named. */
export function leftOutWords(reason: string): { field: string | null; text: string } {
  const moved = /^schema_moved: (.+)$/.exec(reason);
  if (moved) return { field: moved[1] ?? "", text: "" };
  const words: Record<string, string> = {
    outputs_gone: "It shares no output with this change.",
    no_record: "Its record wasn't stored with the signed simulation, so it can't run again.",
    cap: "A simulation runs at most 20 signed scenarios again, and this one was past them.",
  };
  return { field: null, text: words[reason] ?? reason };
}

/** The signed outputs as shown: each one the simulation declares and the case holds, in declared
 * order, named when there's more than one ("Discount $24.75"); "–" when it holds none. */
export function signedFigures(sim: CrSimulation, expected: Inherited["expected"]): Shown[] {
  const names = sim.outputs.map((o) => o.name).filter((o) => o in expected);
  if (!names.length) return [{ system: null, text: "–" }];
  const many = sim.outputs.length > 1;
  return names.map((o) => ({
    system: null,
    ...(many ? { label: outputLabel(o) } : {}),
    ...formatOutput(
      o,
      expected,
      sim.outputs.find((x) => x.name === o),
    ),
  }));
}

/** "Was S7 in CR-1042 v2". */
export const wasIn = (signed: string, cr: string, version: number) =>
  `Was ${signed} in ${cr} v${String(version)}`;
