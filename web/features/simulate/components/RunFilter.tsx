"use client";

// The run filter, under 55rem only: two aria-pressed buttons in a
// labelled group, "Run 1 · workhorse" and "Run 2 · crosscheck", that pick whose cells the Evaluation
// tables show. It sticks right under the section bar while the view scrolls; in the URL as &run=2. It
// filters columns; it isn't a tab.
import { cn } from "@/ui/cn";
import { Check } from "@/ui/icons";
import type { CrSimulation } from "../schemas";
import { useUrlState } from "../useUrlState";

export function RunFilter({ sim, only }: { sim: CrSimulation; only: number }) {
  const url = useUrlState();
  return (
    <div className="bg-canvas tablet:hidden sticky top-17 z-10 -mx-4 px-4 py-1 sm:mx-0 sm:px-0">
      <div
        role="group"
        aria-label="Show the scores of"
        className="bg-card shadow-floating grid auto-cols-fr grid-flow-col gap-0.5 rounded-md p-0.5"
      >
        {sim.runs.map((r) => {
          const on = r.n === only;
          return (
            <button
              key={r.n}
              type="button"
              aria-pressed={on}
              onClick={() => {
                url.set({ run: r.n === 1 ? null : String(r.n) });
              }}
              className={cn(
                "text-ink-muted inline-flex h-10 items-center justify-center gap-1 rounded-sm px-3 font-medium whitespace-nowrap",
                "focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2",
                on && "bg-card text-ink ring-border-strong ring-1",
              )}
            >
              <Check aria-hidden="true" className={cn("size-3.5", !on && "invisible")} />
              {r.label} ·{" "}
              <code translate="no" className="font-mono">
                {r.model}
              </code>
            </button>
          );
        })}
      </div>
    </div>
  );
}
