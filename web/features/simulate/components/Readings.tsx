// A close call's two readings: two panes divided by a hairline
// (stacked under 55rem), "Run 1 `workhorse` reads" (the shown run adds "· the higher score" when the
// scores chose it and the two runs' substance differs), that run's own After line for the system (`runs[].systems[].after`), then each
// differing case's figures from that run, one row per output the API says differs (`differs`): the
// picked cell's own, or the other run's from `dissent`.
// Every figure is the API's, formatted; the lines are model-written text, shown as text.
import { cn } from "@/ui/cn";
import { byRun, type Pick } from "../pick-schemas";
import type { CrSimulation } from "../schemas";
import { ExactValue } from "@/ui/exact-value";
import { cellsFor, runFigures, scored, shownRun } from "../two-runs";
import { SystemLines } from "./SystemLines";

export function Readings({ sim, pick }: { sim: CrSimulation; pick: Pick }) {
  const differing = cellsFor(sim, pick.system).filter((c) => c.two === "close_call");
  // An exact tie isn't higher.
  const tied = byRun(pick.substance, 1) === byRun(pick.substance, 2);
  const higher = scored(sim) && !tied ? shownRun(pick) : null;
  return (
    <div className="tablet:grid-cols-2 border-hairline grid overflow-hidden rounded-md border">
      {sim.runs.map((run, i) => (
        <section
          key={run.n}
          aria-label={`${run.label}'s reading`}
          className={cn(
            "grid content-start gap-2 p-4",
            i > 0 && "border-hairline max-tablet:border-t tablet:border-l",
          )}
        >
          <h5 className="font-semibold">
            {run.label}{" "}
            <code translate="no" className="text-meta text-ink-muted font-mono font-normal">
              {run.model}
            </code>{" "}
            <span className="text-meta text-ink-muted font-normal">
              reads{higher === run.n ? " · the higher score" : ""}
            </span>
          </h5>
          <p className="max-w-[60ch]">
            <SystemLines
              items={run.systems?.find((x) => x.system === pick.system)?.after}
              empty="This run's own words for it didn't come back."
            />
          </p>
          <table className="w-full max-w-sm border-collapse">
            <caption className="sr-only">
              {run.label}&apos;s figures on the cases the runs differ on
            </caption>
            <tbody>
              {differing.flatMap((c) =>
                runFigures(sim, c, run.n).map((f) => (
                  <tr key={`${c.scenario}:${f.output}`}>
                    <th
                      scope="row"
                      className="text-meta text-ink-muted py-0.5 pr-4 text-left font-normal"
                    >
                      {c.scenario} · {f.label}
                    </th>
                    <td className="py-0.5 text-right font-medium whitespace-nowrap tabular-nums">
                      <ExactValue text={f.text} exact={f.exact} />
                    </td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
