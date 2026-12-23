// Two runs' chips: one flat tag per run, "Run 1 `workhorse` ·
// picked for ERPNext"; a picked run's text in ink, an unpicked one ink-muted; a run that didn't
// finish adds Ban and why, in code's words (`failure.words`). Only the alias, never a vendor or model.
import { cn } from "@/ui/cn";
import { Ban } from "@/ui/icons";
import type { CrSimulation } from "../schemas";
import { chipWords } from "../two-runs";

export function PairRunChips({ sim }: { sim: CrSimulation }) {
  return (
    <ul aria-label="The runs" className="flex flex-wrap gap-2">
      {sim.runs.map((run) => {
        const words = chipWords(sim, run.n);
        const picked = sim.picks.some((p) => p.run === run.n) || words === "sets every figure";
        const off = !run.picked_for?.length && !run.ok;
        return (
          <li
            key={run.n}
            className={cn(
              "bg-surface-muted text-meta inline-flex cursor-default flex-wrap items-center gap-x-1.5 rounded-sm px-2 py-0.5",
              picked ? "text-ink" : "text-ink-muted",
            )}
          >
            {off && <Ban aria-hidden="true" className="size-3.5 shrink-0" />}
            <strong className="font-semibold">{run.label}</strong>
            <code translate="no" className="text-ink-muted font-mono">
              {run.model}
            </code>
            <span>
              · {words}
              {off && run.failure ? `: ${run.failure.words}` : ""}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
