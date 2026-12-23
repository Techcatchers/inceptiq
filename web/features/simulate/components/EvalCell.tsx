// One run's cell in a scored section row: its run's label (only when the table is a grid, under
// 55rem), the score with Higher on the higher side, the reasons and their scenario tags, then the
// run's own work. With no scores, "Not scored" and the work. Reasons are the evaluator's: as text.
import { CircleDashed } from "@/ui/icons";
import { ScoreMeter } from "@/ui/score-meter";
import { byRun, type EvalSection } from "../pick-schemas";
import type { CrSimulation } from "../schemas";
import { EvalWork } from "./EvalWork";
import { HigherTag } from "./HigherTag";

const TAG = "bg-surface-muted text-tag text-ink rounded-sm px-1.5 font-mono font-medium";

export function EvalCell(props: {
  s: EvalSection;
  n: number;
  sim: CrSimulation;
  system: string;
  scored: boolean;
}) {
  const { s, n, sim, system, scored } = props;
  const side = scored ? byRun(s.runs, n) : undefined;
  return (
    <div className="grid gap-2">
      <span className="text-meta text-ink-muted tablet:hidden block font-medium">Run {n}</span>
      {!scored && (
        <span className="text-meta text-ink-muted inline-flex items-center gap-1.5">
          <CircleDashed aria-hidden="true" className="size-3.5" />
          Not scored
        </span>
      )}
      {side && (
        <span className="flex flex-wrap items-center gap-2">
          <ScoreMeter mean={side.mean} scores={side.scores} />
          {s.pick === String(n) && <HigherTag />}
        </span>
      )}
      {side && side.reasons.length > 0 && (
        <ul className="grid max-w-[48ch] list-disc gap-1 pl-5">
          {side.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
      {side && side.scenarios.length > 0 && (
        <span className="flex flex-wrap gap-1">
          {side.scenarios.map((id) => (
            <span key={id} translate="no" className={TAG}>
              {id}
            </span>
          ))}
        </span>
      )}
      <EvalWork sim={sim} system={system} section={s.section} n={n} />
    </div>
  );
}
