// Two runs' words on Simulate (ADR 0012 §12):
// the headline and tally from the API's `matrix`, the run
// chips, each system's pick and mark, the close calls, the flow's trace line and the views' section
// index. Every count, score and pick is the API's, or a count of its rows; nothing here computes a
// figure or chooses a run. A k = 3 row has no picks: `isTwoRun` is false and none of this shows.
import { crHref } from "@/features/requests/helpers";
import { andList } from "@/features/requests/question-words";
import { outputLabel } from "@/features/contract/helpers";
import { apart, formatOutput } from "@/lib/numbers";
import { byRun, type Pick, type Section } from "./pick-schemas";
import type { Cell, CrSimulation } from "./schemas";
import type { TwoMark } from "./marks";

/** A two-run row: it has picks (or the evaluator's scores). Old k = 3 rows render as before. */
export const isTwoRun = (sim: CrSimulation) => sim.picks.length > 0 || Boolean(sim.evaluation);

export const labelOf = (sim: CrSimulation, system: string) =>
  sim.systems.find((s) => s.id === system)?.label ?? system;

export const pickOf = (sim: CrSimulation, system: string): Pick | undefined =>
  sim.picks.find((p) => p.system === system);

/** An open close call: no run chosen, nobody answered, not yet left out. */
export const isOpenCall = (p: Pick) => p.verdict === "close_call" && p.run === null && !p.left_out;

/** The run whose lines, flow and code show for a system: the picked run, or for now the
 * provisional one on an open close call. */
export const shownRun = (p: Pick | undefined) => p?.run ?? p?.provisional_run ?? null;

/** The close calls still open, in the API's order. */
export const openCalls = (sim: CrSimulation) => sim.picks.filter(isOpenCall);

/** Whether the evaluator's scores came back (in at least one order). */
export const scored = (sim: CrSimulation) =>
  Boolean(sim.evaluation && sim.evaluation.state !== "failed");

/** One run alone: every system's pick is `single`. */
export const oneRun = (sim: CrSimulation) =>
  sim.picks.length > 0 && sim.picks.every((p) => p.verdict === "single");

/** The run that didn't finish when one run stands alone ("Run 2"), from its empty `picked_for`. */
const unfinished = (sim: CrSimulation) => sim.runs.find((r) => !r.picked_for?.length);

const cases = (n: number) => `${String(n)} ${n === 1 ? "case" : "cases"}`;

/** The summary's headline (§3): "Two runs · agree on 18 of 21 results · 1 close call, asked". The
 * counts are `matrix`'s; one run's cells (`single`) are left out of "of". */
function finishedHeadline(sim: CrSimulation): string {
  if (oneRun(sim)) {
    const off = unfinished(sim);
    return `One run, not cross-checked${off ? ` · ${off.label} didn't finish` : ""}`;
  }
  const m = sim.matrix;
  const parts = ["Two runs"];
  if (m) parts.push(`agree on ${String(m.agree)} of ${String(m.cells - m.single)} results`);
  const open = openCalls(sim);
  if (open.length) {
    const asked = open.every((p) => p.question) ? "asked" : "not asked yet";
    parts.push(`${String(open.length)} close ${open.length === 1 ? "call" : "calls"}, ${asked}`);
  }
  const singles = m?.single_systems ?? [];
  if (singles.length) parts.push(`${andList(singles.map((s) => labelOf(sim, s)))} from one run`);
  const clear = sim.picks.filter((p) => p.verdict === "clear" && p.run !== null);
  if (!open.length && clear.length)
    parts.push(
      `the evaluator picked ${andList(clear.map((p) => `Run ${String(p.run)} for ${labelOf(sim, p.system)}`))}`,
    );
  return parts.join(" · ");
}

/** While the evaluator scores (§12.15): "Two runs · agree on 31 of 31 results · the evaluator is
 * choosing which run to use". */
export function twoHeadline(sim: CrSimulation): string {
  if (sim.phase !== "evaluating" || oneRun(sim)) return finishedHeadline(sim);
  const m = sim.matrix;
  const agree = m ? [`agree on ${String(m.agree)} of ${String(m.cells - m.single)} results`] : [];
  return ["Two runs", ...agree, "the evaluator is choosing which run to use"].join(" · ");
}

export interface TallyItem {
  mark: TwoMark;
  label: string;
  /** The close calls' question labels, linked to For you. */
  asked: string[];
}

/** The tally (§3): "18 agree · 1 differs · 2 in a close call · asked as D3", from `matrix`. */
export function twoTally(sim: CrSimulation): TallyItem[] {
  const m = sim.matrix;
  if (!m) return [];
  const asked = openCalls(sim).flatMap((p) => (p.question ? [p.question.label] : []));
  // While the evaluator scores (§12.15), every difference is one it's choosing, close call or not.
  if (sim.phase === "evaluating") {
    const differ = m.differ + m.close_call;
    const items: TallyItem[] = [
      { mark: "agree", label: `${String(m.agree)} agree`, asked: [] },
      { mark: "differ", label: `${String(differ)} the evaluator is choosing`, asked: [] },
      { mark: "single", label: `${String(m.single)} from one run`, asked: [] },
    ];
    const counts = { agree: m.agree, differ, single: m.single, close_call: 0 };
    return items.filter((t) => counts[t.mark] > 0);
  }
  const items: TallyItem[] = [
    { mark: "agree", label: `${String(m.agree)} agree`, asked: [] },
    {
      mark: "differ",
      label: `${String(m.differ)} ${m.differ === 1 ? "differs" : "differ"}`,
      asked: [],
    },
    { mark: "close_call", label: `${String(m.close_call)} in a close call`, asked },
    { mark: "single", label: `${String(m.single)} from one run`, asked: [] },
  ];
  const shown = items.filter((t) => m[t.mark] > 0);
  return shown.length ? shown : items.slice(0, 1);
}

/** A run chip's words after its label and alias: "picked for ERPNext", "picked for nothing yet",
 * "sets every figure" (one run), or why it didn't finish. Picked means the picks' `run`, so an open
 * close call's provisional run isn't counted. */
export function chipWords(sim: CrSimulation, n: number): string {
  const run = sim.runs.find((r) => r.n === n);
  if (oneRun(sim)) return run?.picked_for?.length ? "sets every figure" : "didn't finish";
  const mine = sim.picks.filter((p) => p.run === n).map((p) => labelOf(sim, p.system));
  // While the evaluator scores, code's picks are provisional (§12.15).
  if (sim.phase === "evaluating")
    return run?.ok ? "finished · the evaluator is scoring it" : "didn't finish";
  const words = mine.length ? `picked for ${andList(mine)}` : "picked for nothing yet";
  // Run 1 writes the frame unless it swapped (§12.4): only the swap is worth saying.
  return n !== 1 && run?.wrote_frame ? `${words} · wrote the frame` : words;
}

/** A system's cells, in the API's scenario order. */
export const cellsFor = (sim: CrSimulation, system: string): Cell[] =>
  sim.cells.filter((c) => c.system === system);

const MARK_RANK: Record<TwoMark, number> = { agree: 0, single: 1, differ: 2, close_call: 3 };

/** A scenario's mark: its worst cell's (close call, then differ, then one run, then agree). */
export function worstMark(cells: Cell[]): Cell | undefined {
  return [...cells]
    .filter((c) => c.two)
    .sort((a, b) => MARK_RANK[b.two ?? "agree"] - MARK_RANK[a.two ?? "agree"])[0];
}

/** The system card's header mark (§2): "Runs differ on 1 case", "Runs agree on every case",
 * "Close call · asked as D3", "One run". */
export function systemMark(sim: CrSimulation, p: Pick): { mark: TwoMark; text: string } {
  if (p.verdict === "single") return { mark: "single", text: "One run" };
  // While the evaluator scores (§12.15), a difference isn't a close call yet: it's being chosen.
  const differs = cellsFor(sim, p.system).some((c) => c.two === "differ" || c.two === "close_call");
  if (sim.phase === "evaluating" && differs)
    return { mark: "differ", text: "The evaluator is choosing" };
  if (p.verdict === "close_call") {
    if (p.left_out) return { mark: "close_call", text: "Close call · left out" };
    if (p.run !== null) return { mark: "close_call", text: `Close call · ${chooser(p)}` };
    return {
      mark: "close_call",
      text: p.question ? `Close call · asked as ${p.question.label}` : "Close call",
    };
  }
  const differ = cellsFor(sim, p.system).filter((c) => c.two === "differ").length;
  if (differ) return { mark: "differ", text: `Runs differ on ${cases(differ)}` };
  return { mark: "agree", text: "Runs agree on every case" };
}

/** Who chose an answered close call: "Mei Tanaka chose · D3" (the API's `answered_by`). */
function chooser(p: Pick): string {
  const who = p.answered_by ? `${p.answered_by.display_name} chose` : "chosen";
  return p.question ? `${who} · ${p.question.label}` : who;
}

const SECTION_WORDS: Record<Section, string> = {
  logic: "logic",
  params: "params",
  edge_cases: "edge cases",
  explanation: "the explanation",
  draft: "the draft",
};
const sectionWords = (s: Section) => SECTION_WORDS[s];

/** What "scored 11.5 to 7, of 12" means, for its title. */
export const SUBSTANCE_TITLE = "Logic, params and edge cases: the sections that decide figures";

const num = (v: number) => String(v);

/** "scored 11.5 to 7, of 12": the shown run's substance first, from the API's scores. */
export function scoreLine(p: Pick): string | null {
  const first = shownRun(p) ?? 1;
  const mine = byRun(p.substance, first);
  const theirs = byRun(p.substance, 3 - first);
  if (mine === undefined || theirs === undefined) return null;
  return `${num(mine)} to ${num(theirs)}, of ${num(p.substance_max)}`;
}

export interface PickWords {
  /** Line 1, in 600: "Run 2 · higher on logic, params and edge cases", "Nothing yet". */
  lead: string;
  /** After it, in meta: "scored 11.5 to 7, of 12", "scored too close to choose · 11 to 10.5". */
  meta: string | null;
}

/** The Picked block's first line (§1, `PickBlock`), by verdict and who chose. */
export function pickWords(p: Pick): PickWords {
  const score = scoreLine(p);
  if (p.verdict === "close_call" && p.run === null) {
    if (p.left_out)
      return { lead: "Nothing · the runs read it differently and nobody chose", meta: null };
    return score
      ? { lead: "Nothing yet", meta: `scored too close to choose · ${score}` }
      : { lead: "Nothing yet", meta: "no scores to choose by" };
  }
  const run = `Run ${String(p.run ?? "")}`;
  if (p.verdict === "single") return { lead: `${run} · one run, not cross-checked`, meta: null };
  if (p.by === "answer")
    return { lead: `${run} · ${chooser(p)}`, meta: score && `scored ${score}` };
  if (p.by === "code")
    return { lead: `${run} · code's choice: both passed every check`, meta: null };
  const higher = p.higher_on.length
    ? `higher on ${andList(p.higher_on.map(sectionWords))}`
    : "the evaluator's pick";
  return { lead: `${run} · ${higher}`, meta: score && `scored ${score}` };
}

/** The flow's trace line (§3): "Run 2's trace for IQ Financial Plan · Run 1's for ERPNext", or
 * "Run 1's trace" when one run shows everywhere; ", until D3 is answered" on an open close call. */
export function traceLine(sim: CrSimulation): string | null {
  const shown = sim.picks.flatMap((p) => {
    const n = shownRun(p);
    if (n === null) return [];
    const until = isOpenCall(p) && p.question ? `, until ${p.question.label} is answered` : "";
    return [{ n, label: labelOf(sim, p.system), until }];
  });
  if (!shown.length) return null;
  const runs = new Set(shown.map((s) => s.n));
  const [only] = shown;
  if (runs.size === 1 && only && shown.every((s) => !s.until))
    return `Run ${String(only.n)}'s trace`;
  return shown
    .map((s, i) => `Run ${String(s.n)}'s${i === 0 ? " trace" : ""} for ${s.label}${s.until}`)
    .join(" · ");
}

export interface IndexLink {
  id: string;
  label: string;
  count?: number;
}

/** Section anchors, `#s-<name>`; the Evaluation view's systems are `#e-<system>`. */
export const sectionId = (name: string) => `s-${name}`;
/** A system's heading (k = 3 row or two-run card), which View the draft scrolls to and focuses. */
export const systemRowId = (system: string) => `system-${system}`;
export const evalSystemId = (system: string) => `e-${system}`;
export const closeCallId = (system: string) => `cc-${system}`;
export const scenarioRowId = (scenario: string) => `sc-${scenario}`;

/** The systems Evaluation scores: those with a pick or the evaluator's sections (a data source with
 * no logic of its own has neither). */
export const evaluatedSystems = (sim: CrSimulation) =>
  sim.systems.filter(
    (s) =>
      sim.picks.some((p) => p.system === s.id) ||
      sim.evaluation?.systems.some((e) => e.system === s.id),
  );

/** The section bar's links per view (§0a): close calls only when one is open, Approve only with
 * the approve slot. */
export function sectionIndex(
  sim: CrSimulation,
  view: "combined" | "evaluation",
  slots: { approve: boolean } = { approve: true },
): IndexLink[] {
  if (view === "evaluation")
    return [
      { id: sectionId("summary"), label: "Summary" },
      { id: sectionId("scores"), label: "Scores" },
      { id: sectionId("systems"), label: "Systems", count: evaluatedSystems(sim).length },
      { id: sectionId("coverage"), label: "Coverage" },
    ];
  const calls = openCalls(sim).length;
  const links: IndexLink[] = [
    { id: sectionId("summary"), label: "Summary" },
    { id: sectionId("systems"), label: "Systems", count: sim.systems.length },
  ];
  if (calls) links.push({ id: sectionId("close-calls"), label: "Close calls", count: calls });
  links.push(
    { id: sectionId("flow"), label: "Flow" },
    { id: sectionId("scenarios"), label: "Scenarios", count: combinedScenarios(sim).length },
    { id: sectionId("try"), label: "Try" },
  );
  // Only the sections that render: Approve needs the approve slot.
  if (slots.approve) links.push({ id: sectionId("approve"), label: "Approve" });
  return links;
}

/** The request's own scenarios Combined shows: every case both runs wrote, kept records too, less a
 * coverage duplicate both runs gave its twin's outputs (`in_combined`). A signed contract's cases
 * have their own card. */
export const combinedScenarios = (sim: CrSimulation) =>
  sim.scenarios.filter((s) => s.by !== "inherited" && s.in_combined);

/** "4 from Run 1 · 3 of Run 2's cases": the union's make-up, counted from `scenarios[].by`. */
export function unionLine(sim: CrSimulation): string {
  const shown = combinedScenarios(sim);
  const of = (by: string) => shown.filter((s) => s.by === by).length;
  const parts = [];
  if (of("run1")) parts.push(`${String(of("run1"))} from Run 1`);
  if (of("run2")) parts.push(`${String(of("run2"))} of Run 2's cases`);
  if (of("kept")) parts.push(`${String(of("kept"))} kept`);
  return parts.join(" · ");
}

/** "Run 1's case": who wrote a scenario (§1b's provenance tag); null for a kept record. */
export const caseTag = (by: string) =>
  by === "run1" ? "Run 1's case" : by === "run2" ? "Run 2's case" : null;

/** A run in the code pickers, on a two-run row: " · crosscheck · picked", " · crosscheck · until D3",
 * or " · workhorse"; empty on a k = 3 row. */
export function codeRunTag(sim: CrSimulation, system: string, n: number): string {
  const p = pickOf(sim, system);
  if (!p) return "";
  const model = sim.runs.find((r) => r.n === n)?.model ?? "";
  const mine = shownRun(p) === n;
  const until = isOpenCall(p) && p.question ? ` · until ${p.question.label}` : " · picked";
  return ` · ${model}${mine ? until : ""}`;
}

export interface RunFigure {
  output: string;
  /** "Discount": the output in words. */
  label: string;
  text: string;
  /** The unrounded value with its unit, only when `text` is rounded. */
  exact?: string;
}

/** A run's figures for a cell, formatted (exact where they'd read like the other run's): for each
 * output the API says differs (`differs`, in declared order), the picked run's own or the other's
 * from `dissent`. With none named, every
 * declared output, in order (CR-1063: an intermediate first, the rounded result after it). The web
 * never works out which output differs. */
export function runFigures(sim: CrSimulation, cell: Cell, n: number): RunFigure[] {
  const all = sim.outputs.length ? sim.outputs.map((o) => o.name) : [""];
  const named = cell.differs.length ? cell.differs : all;
  const of = (run: number) =>
    cell.picked === run ? cell.to_be : cell.dissent?.find((d) => d.run === run)?.to_be;
  const figure = (run: number, output: string) =>
    formatOutput(
      output,
      of(run),
      sim.outputs.find((o) => o.name === output),
    );
  // Against the other run's figure: two that round alike while they differ read exact (apart).
  const other = n === 1 ? 2 : 1;
  return named.map((output) => {
    const [mine = figure(n, output)] = apart([figure(n, output), figure(other, output)]);
    return { output, label: outputLabel(output), ...mine };
  });
}

/** "Discount $214.00 · Net total $4,066.00": a run's figures for a cell, each named. */
export const runFiguresText = (sim: CrSimulation, cell: Cell, n: number) =>
  runFigures(sim, cell, n)
    .map((f) => `${f.label} ${f.text}`)
    .join(" · ");

/** Whose draft the Change block shows: "Run 2's draft for ERPNext", then ", until D3 is answered"
 * on an open close call. */
export function draftWhose(p: Pick, label: string): string {
  const until = isOpenCall(p) && p.question ? `, until ${p.question.label} is answered` : "";
  return `Run ${String(shownRun(p) ?? "")}'s draft for ${label}${until}`;
}

/** A system with no change: a consumer reads the rule where it lives; anything else stays as is. */
export function noChangeWords(
  sim: CrSimulation,
  system: { label: string; roles: readonly string[] },
): string {
  if (!system.roles.includes("consumer")) return `None suggested: ${system.label} stays as it is.`;
  const homes = sim.systems.filter((s) => s.roles.includes("change_target")).map((s) => s.label);
  return `None suggested. A consumer only reads the rule${homes.length ? `; it lives in ${andList(homes)}` : ""}.`;
}

/** For you, landing on a close call's question card (`&at=question:<id>`, the CR page's jump). */
export const answerHref = (cr: string, question: { id: string } | null | undefined) =>
  crHref(cr, "foryou", question ? { at: `question:${question.id}` } : {});
