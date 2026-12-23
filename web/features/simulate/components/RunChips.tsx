// One chip per run (DESIGN.md, Run summary): a hairline box with "Run 1 · <model>", the run that
// sets the figures outlined in border-strong, and a run that didn't run everywhere dashed on surface
// with Ban and why.
import { cn } from "@/ui/cn";
import { Ban, CircleCheck } from "@/ui/icons";
import { runLabel } from "../helpers";
import type { CrSimulation } from "../schemas";

export function RunChips({ sim }: { sim: CrSimulation }) {
  return (
    <ul aria-label="The runs" className="flex flex-wrap gap-2">
      {sim.runs.map((run, i) => {
        const sets = i === sim.canonical;
        const Icon = run.ok ? CircleCheck : Ban;
        return (
          // A run is its position (run 1, 2, 3); two may share a code hash.
          <li
            key={i}
            className={cn(
              "inline-flex min-h-8 items-center gap-1.5 rounded-md border px-2.5 py-1",
              run.ok ? "bg-card" : "bg-surface border-dashed",
              sets ? "border-border-strong" : "border-hairline",
            )}
          >
            <Icon aria-hidden="true" className="text-ink-muted size-3.5 shrink-0" />
            <span>{runLabel(sim, i)}</span>
            {sets && <span className="text-meta text-ink-muted">· sets the figures</span>}
            {!run.ok && (
              <span className="text-meta text-ink-muted">· didn&apos;t run everywhere</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
