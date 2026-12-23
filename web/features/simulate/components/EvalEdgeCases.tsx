// One run's Edge cases work in the Evaluation table: only the cases where the two runs differ (the
// scenario and this run's figure for each output the API says differs, labelled; tabular and
// right-aligned), then how many are the same as the other
// run's. Every figure is the API's.
import type { CrSimulation } from "../schemas";
import { ExactValue } from "@/ui/exact-value";
import { cellsFor, runFigures } from "../two-runs";

export function EvalEdgeCases({
  sim,
  system,
  n,
}: {
  sim: CrSimulation;
  system: string;
  n: number;
}) {
  const all = cellsFor(sim, system);
  const differ = all.filter((c) => c.two === "differ" || c.two === "close_call");
  const rest = all.length - differ.length;
  return (
    <div className="text-meta grid gap-1">
      {differ.length > 0 && (
        <table className="w-full max-w-xs border-collapse">
          <caption className="sr-only">Run {n}&apos;s figures where the runs differ</caption>
          <tbody>
            {differ.flatMap((c) =>
              runFigures(sim, c, n).map((f) => (
                <tr
                  key={`${c.scenario}:${f.output}`}
                  className="border-hairline border-t first:border-t-0"
                >
                  <th scope="row" className="py-1 pr-3 text-left font-normal">
                    {c.scenario} · {f.label}
                  </th>
                  <td className="py-1 text-right font-medium whitespace-nowrap tabular-nums">
                    <ExactValue text={f.text} exact={f.exact} />
                  </td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      )}
      {rest > 0 && (
        <span className="text-ink-muted">
          {differ.length
            ? `The same as Run ${String(3 - n)} on the other ${String(rest)} ${rest === 1 ? "case" : "cases"}`
            : `The same results as Run ${String(3 - n)} on all ${String(rest)} cases`}
        </span>
      )}
    </div>
  );
}
