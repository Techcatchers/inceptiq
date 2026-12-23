"use client";

// One system's scores: a native table, Section · Run 1 · Run 2
// (the picked run's header adds "· picked"), Code checks first (gates, not scored), then the API's
// sections in its order. A row header has the section, what it judges and its pick ("→ Run 2 higher",
// "Tie · the score changed with the order"); a cell is EvalCell. With no scores, every score, reason,
// Higher and pick hides ("Not scored"); with one run passing, the scored rows collapse to one line.
// Under 55rem it re-lays as a grid, keeping explicit table roles, and the run filter shows one run's
// cells.
import { cn } from "@/ui/cn";
import { ArrowDownUp } from "@/ui/icons";
import type { EvalSection, Pick } from "../pick-schemas";
import type { CrSimulation, System } from "../schemas";
import { SECTION_NAMES, sectionJudges, sectionPick } from "../eval-words";
import { oneRun, shownRun } from "../two-runs";
import { CodeChecks } from "./CodeChecks";
import { EvalCell } from "./EvalCell";
import { EVAL_CELL, EVAL_HEAD, EVAL_ROW } from "./eval-table-styles";

interface Props {
  sim: CrSimulation;
  system: System;
  pick: Pick | undefined;
  sections: EvalSection[];
  /** Whether scores show: false when the evaluator's scoring didn't come back. */
  scored: boolean;
  /** Under 55rem, the run whose cells show (the run filter); both above it. */
  only: number;
}

export function EvalTable({ sim, system, pick, sections, scored, only }: Props) {
  // One run alone: only its column (the other never passed a check anywhere).
  const runs = oneRun(sim) ? sim.runs.filter((r) => r.picked_for?.length) : sim.runs;
  const picked = pick?.run === null ? null : shownRun(pick);
  const hidden = (n: number) => (n !== only && runs.length > 1 ? "max-tablet:hidden" : "");
  const collapsed =
    runs.length < 2
      ? `Nothing to score: only ${runs[0]?.label ?? "one run"} passed.`
      : `Not scored: only one run passed the checks for ${system.label}.`;
  return (
    <table role="table" className="max-tablet:block w-full border-collapse">
      <caption className="sr-only">{system.label}: each section&apos;s score for each run</caption>
      <thead role="rowgroup" className="max-tablet:hidden">
        <tr role="row">
          <th role="columnheader" scope="col" className={cn(EVAL_HEAD, "w-[28%]")}>
            Section
          </th>
          {runs.map((r) => (
            <th key={r.n} role="columnheader" scope="col" className={EVAL_HEAD}>
              {r.label}{" "}
              <code translate="no" className="font-mono font-normal">
                {r.model}
              </code>
              {picked === r.n && " · picked"}
            </th>
          ))}
        </tr>
      </thead>
      <tbody role="rowgroup" className="max-tablet:block">
        <tr role="row" className={EVAL_ROW}>
          <th role="rowheader" scope="row" className={cn(EVAL_CELL, "text-left font-normal")}>
            <span className="block font-semibold">Code checks</span>
            <span className="text-meta text-ink-muted block">Gates, before any score</span>
          </th>
          {runs.map((r) => (
            <td key={r.n} role="cell" className={cn(EVAL_CELL, hidden(r.n))}>
              <span className="text-meta text-ink-muted tablet:hidden mb-1 block font-medium">
                {r.label}
              </span>
              <CodeChecks
                run={r.systems?.find((x) => x.system === system.id)}
                label={system.label}
              />
            </td>
          ))}
        </tr>
        {pick?.verdict === "single" ? (
          <tr role="row" className={EVAL_ROW}>
            <td role="cell" colSpan={runs.length + 1} className={cn(EVAL_CELL, "text-ink-muted")}>
              {collapsed}
            </td>
          </tr>
        ) : (
          sections.map((s) => (
            <tr key={s.section} role="row" className={EVAL_ROW}>
              <th role="rowheader" scope="row" className={cn(EVAL_CELL, "text-left font-normal")}>
                <span className="block font-semibold">{SECTION_NAMES[s.section]}</span>
                <span className="text-meta text-ink-muted block">
                  {sectionJudges(s.section, system)}
                </span>
                {scored && (
                  <span className="text-meta mt-1 inline-flex items-center gap-1">
                    {s.order_flip && <ArrowDownUp aria-hidden="true" className="size-3.5" />}
                    {sectionPick(s)}
                  </span>
                )}
              </th>
              {runs.map((r) => (
                <td key={r.n} role="cell" className={cn(EVAL_CELL, hidden(r.n))}>
                  <EvalCell s={s} n={r.n} sim={sim} system={system.id} scored={scored} />
                </td>
              ))}
            </tr>
          ))
        )}
      </tbody>
    </table>
  );
}
