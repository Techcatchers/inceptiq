"use client";

// Show runs' After table: per system, each run's figure, exact (never rounded: runs that differ
// past the shown digits never read alike, and a keyboard reaches every digit here, CR-1063), with
// differences from run 1 underlined and in weight 600, so they never rest on the underline alone.
// Tabular and right-aligned; a long figure wraps inside its column, so every run stays in view.
import { outputLabel } from "@/features/contract/helpers";
import { useSimulateView } from "../context";
import { afterWords, cellsOf, runValues } from "../helpers";
import type { Scenario } from "../schemas";

export function RunsTable({ scenario: s }: { scenario: Scenario }) {
  const { sim } = useSimulateView();
  const cells = cellsOf(sim, sim.cells, s.id);
  const label = (system: string) => sim.systems.find((x) => x.id === system)?.label ?? system;
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label={`${s.id}: each run's figure`}
      className="bg-card border-hairline focus-visible:outline-accent overflow-x-auto rounded-md border outline-none focus-visible:outline-2"
    >
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">
          {s.id}: {outputLabel(sim.outputs[0]?.name ?? "")} {afterWords(sim)}, per system and run
        </caption>
        <thead>
          <tr>
            <th scope="col" className="text-meta text-ink-muted bg-surface px-3 py-2 font-medium">
              After
            </th>
            {sim.runs.map((_, i) => (
              <th
                key={i}
                scope="col"
                className="text-meta text-ink-muted bg-surface px-3 py-2 text-right font-medium"
              >
                Run {i + 1}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cells.map((c) => {
            const values = runValues(sim, c);
            return (
              <tr key={c.system} className="border-hairline border-t">
                <th scope="row" className="px-3 py-2 font-normal">
                  {label(c.system)}
                </th>
                {values.map((v, i) => (
                  <td
                    key={i}
                    className={`px-3 py-2 text-right [overflow-wrap:anywhere] tabular-nums ${i > 0 && v !== values[0] ? "font-semibold underline decoration-1 underline-offset-[0.2em]" : ""}`}
                  >
                    {v}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
