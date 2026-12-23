"use client";

// A system's change (what View code opens, for everyone, since 17 Nov): the
// change a run drafted, as a git-style diff. A formula change is the cited formula against the new
// one, word by word; a code change is the run's patch with its hunks. No draft says why, with the
// cited source as it is: PROTOLAB set it aside (check 6 refused it), "No change to <system>" (not a
// change target), or "This run didn't write a change"; each cited source then carries a Today tag,
// so it never reads as the change. A simulation from before PROTOLAB drafted (0.2.0: no run drafted
// anything) says so, with Re-run for those who may. Each run drafts its own, so the run picker
// stays. Drafts are suggestions, never applied, and untrusted: shown as text. Formulas wrap; code
// scrolls sideways. A what-if (the frame's `no_change`) proposes nothing: it says so, first.
import type { ReactNode } from "react";
import { TAG } from "@/features/contract/components/draft-styles";
import { commitTitle, withCommit } from "@/features/contract/helpers";
import { PatchDiff } from "@/ui/patch-diff";
import { Select } from "@/ui/select";
import { SourceLines } from "@/ui/source-lines";
import { WordDiff } from "@/ui/word-diff";
import { type SimulateView, useSimulateView } from "../context";
import { citedLines, type codeRuns, shortPath } from "../helpers";
import type { CrSimulation, System } from "../schemas";
import { RerunAction } from "./RerunAction";

type Run = ReturnType<typeof codeRuns>[number];

const STRIP =
  "bg-surface text-meta text-ink-muted border-hairline flex min-h-10 flex-wrap items-center gap-x-3 gap-y-1 border-t px-card-x py-1";

const KIND = { code: "Code patch", planning_formula: "Formula change" } as const;

/** The run picker, when more than one run wrote code for the system. */
function runPicker(
  system: string,
  runs: Run[],
  pick: { at: number; onPick: (at: number) => void },
) {
  const { at, onPick } = pick;
  if (runs.length < 2) return null;
  return (
    <Select
      aria-label={`Run, for ${system}'s change`}
      className="ml-auto w-auto min-w-0"
      value={String(at)}
      onChange={(e) => {
        onPick(Number(e.target.value));
      }}
    >
      {runs.map((r, i) => (
        // A run is its position; two may share a code hash.
        <option key={i} value={i}>
          {r.label}
        </option>
      ))}
    </Select>
  );
}

/** No run drafted anything, and none had a draft refused: PROTOLAB before 0.3.0. `# Note:` read
 * from the runs, since the API doesn't send PROTOLAB's version; a newer run that drafted nothing
 * anywhere reads the same. Use the version once CrSimulationOut carries it. */
const predatesDrafts = (sim: CrSimulation) =>
  sim.runs.length > 0 &&
  sim.runs.every((r) => !r.failures.includes("draft_refused") && r.code.every((c) => !c.draft));

/** PROTOLAB 0.7.1 (CR-1065): the request changes nothing yet, so no run proposes a change. */
function whatIfWords(system: System, sim: CrSimulation): string | null {
  if (!sim.no_change) return null;
  const where = sim.no_change.decision ? `${sim.no_change.decision} says` : "the request says";
  return `What-if only: nothing is proposed for ${system.label}, as ${where}. The figures show what the what-if would change.`;
}

/** Why there's no draft: check 6 refused it, the system needs none, the simulation predates drafts
 * (Re-run when the caller may), or the run wrote none. The last two say what the sources below are. */
function why(system: System, run: Run | undefined, view: SimulateView) {
  const whatIf = whatIfWords(system, view.sim);
  if (whatIf) return { text: whatIf };
  // Note: failures are per run, not per system; a refusal with this system's draft missing is
  // read as this system's. Name the system once SimRunOut's failures carry it.
  if (run?.failures.includes("draft_refused"))
    return {
      text: "PROTOLAB set aside this run's change: it used a figure or a line it wasn't sent.",
    };
  if (!system.roles.includes("change_target"))
    return { text: `No change to ${system.label}: it stays as it is.` };
  const below = system.sources?.length
    ? system.kind === "planning"
      ? " Below are today's formulas it read."
      : " Below is today's code it read."
    : "";
  if (!predatesDrafts(view.sim))
    return { text: `This run didn't write a change for ${system.label}.${below}` };
  const rerun = view.steer && !view.running && !view.stale;
  const next = rerun
    ? "Re-run to see the change as a diff."
    : "A new run shows the change as a diff.";
  return {
    text: `This simulation ran before PROTOLAB drafted changes. ${next}${below}`,
    predates: true,
    rerun,
  };
}

/** No draft: why, then each cited source as it is today. */
function noDraft(system: System, why: string, action: ReactNode) {
  const planning = system.kind === "planning";
  return (
    <div className="grid grid-cols-[minmax(0,1fr)]">
      <div className={STRIP}>
        <p className="text-body text-ink max-w-[72ch]">{why}</p>
        {action}
      </div>
      {(system.sources ?? []).map((s) => (
        <SourceLines
          key={s.ref}
          system={system.label}
          className="border-t"
          tag="Today"
          source={{
            label: withCommit(shortPath(s.path), system.commit),
            title: commitTitle(system.commit),
            startLine: s.start_line,
            text: s.text,
            cited: citedLines(system, s.ref),
            formula: planning,
          }}
        />
      ))}
    </div>
  );
}

export function SystemChange({
  system,
  runs,
  at,
  onPick,
}: {
  system: System;
  runs: Run[];
  at: number;
  onPick: (at: number) => void;
}) {
  const view = useSimulateView();
  const draft = runs[at]?.draft ?? null;
  const picker = runPicker(system.label, runs, { at, onPick });
  if (!draft) {
    const none = why(system, runs[at], view);
    // Before drafts every run reads the same, so Re-run takes the picker's place.
    const action = none.rerun ? (
      <RerunAction id={view.id} results onAccepted={view.focusDrafting} />
    ) : (
      !none.predates && picker
    );
    return noDraft(system, none.text, action);
  }
  const target = system.sources?.find((s) => s.ref === draft.target_ref);
  const label = `${KIND[draft.kind]} for ${system.label}: ${draft.target_ref}`;
  const head = (
    <>
      <span className={TAG}>{KIND[draft.kind]}</span>
      <span className="text-tag bg-surface-muted rounded-sm px-1.5">Not applied</span>
      <code translate="no" className="min-w-0 truncate font-mono">
        {target ? shortPath(target.path) : draft.target_ref}
      </code>
      {picker}
    </>
  );
  if (draft.kind === "code")
    return (
      <div className="grid grid-cols-[minmax(0,1fr)]">
        <div className={STRIP}>{head}</div>
        <div className="border-hairline border-t">
          <PatchDiff label={label} patch={draft.text} />
        </div>
      </div>
    );
  return (
    <div className="grid grid-cols-[minmax(0,1fr)]">
      <WordDiff label={label} before={target?.text ?? ""} after={draft.text} toolbar={head} />
      {!target && (
        <p className="text-meta text-ink-muted px-card-x border-hairline border-t py-2">
          The formula PROTOLAB read for this line item wasn&apos;t kept: this is the new formula in
          full.
        </p>
      )}
    </div>
  );
}
