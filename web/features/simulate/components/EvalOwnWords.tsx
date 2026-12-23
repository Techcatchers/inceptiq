// One run's own words under a section's score, from
// `runs[].systems[]`: Logic, what it cites ("Cites REV01.Net Price"); Params, each param it read with
// its value and source, or "read, not used"; Explanation, its After line, and its Today line too when
// the two runs' Today lines differ. Empty when that run's logic didn't come back. Model-written lines
// are shown as text; values are the API's.
import { valueWords } from "../flow-view";
import { paramSourceWords } from "../eval-words";
import type { CrSimulation } from "../schemas";
import { SystemLines } from "./SystemLines";

const LABEL = "text-meta text-ink-muted";

export function EvalOwnWords(props: {
  sim: CrSimulation;
  system: string;
  section: "logic" | "params" | "explanation";
  n: number;
}) {
  const { sim, system, section, n } = props;
  const own = (k: number) =>
    sim.runs.find((r) => r.n === k)?.systems?.find((s) => s.system === system);
  const mine = own(n);
  if (!mine) return null;
  if (section === "logic") {
    const refs = [...new Set(mine.cites.map((c) => c.ref))];
    return refs.length ? (
      <p className="text-meta text-ink-muted">
        Cites{" "}
        <code translate="no" className="font-mono break-all">
          {refs.join(", ")}
        </code>
      </p>
    ) : null;
  }
  if (section === "params") {
    if (!mine.params_read.length) return null;
    return (
      <ul className="text-meta grid gap-0.5">
        {mine.params_read.map((p) => {
          const param = sim.params.find((x) => x.name === p.name);
          const from = param ? paramSourceWords(param.source) : "";
          return (
            <li key={p.name}>
              <code translate="no" className="font-mono">
                {p.name}
              </code>{" "}
              {p.used && param ? (
                <span>
                  {valueWords(param.value)}
                  {from && <span className="text-ink-muted"> · {from}</span>}
                </span>
              ) : (
                <span className="text-ink-muted">read, not used</span>
              )}
            </li>
          );
        })}
      </ul>
    );
  }
  const other = own(3 - n);
  const todayDiffers =
    JSON.stringify(mine.today.map((l) => l.text)) !==
    JSON.stringify((other?.today ?? []).map((l) => l.text));
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
      {todayDiffers && (
        <>
          <dt className={LABEL}>Today</dt>
          <dd>
            <SystemLines items={mine.today} empty="Not stated." />
          </dd>
        </>
      )}
      <dt className={LABEL}>After</dt>
      <dd>
        <SystemLines items={mine.after} empty="Not stated." />
      </dd>
    </dl>
  );
}
