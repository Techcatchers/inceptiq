// The pinned simulation's agreement tally, each run with its model and code hash, and where its
// records came from (How sure the simulation is).
import { AgreementMark } from "@/ui/agreement-mark";
import { mixLine, runWords, tally } from "../helpers";
import type { Contract, CrSimulation } from "../schemas";

export function SimulationRuns({ sim, contract }: { sim: CrSimulation; contract: Contract }) {
  const k = sim.runs.length;
  const t = tally(sim);
  return (
    <>
      <ul aria-label="Agreement" className="flex flex-wrap gap-x-4 gap-y-1">
        <li>
          <AgreementMark agreement="agreed">
            {t.agreed.length} agree {k}/{k}
          </AgreementMark>
        </li>
        {t.majority.length > 0 && (
          <li>
            <AgreementMark agreement="majority">
              {t.majority.length} by majority: {t.majority.join(", ")}
            </AgreementMark>
          </li>
        )}
        {t.disagree.length > 0 && (
          <li>
            <AgreementMark agreement="disagree">
              {t.disagree.length} left out: {t.disagree.join(", ")}
            </AgreementMark>
          </li>
        )}
      </ul>
      <ul className="divide-hairline grid divide-y">
        {sim.runs.map((run, i) => (
          // A run is its position (run 1, 2, 3); two may share a code hash.
          <li key={i} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-2">
            <strong className="font-semibold">Run {i + 1}</strong>
            <span className="min-w-0 flex-1">{runWords(run, i, sim.canonical)}</span>
            <code
              translate="no"
              className="text-meta text-ink-muted font-mono"
              title={run.code_hash}
            >
              {run.code_hash.slice(0, 7)}
            </code>
          </li>
        ))}
      </ul>
      <p className="text-meta text-ink-muted max-w-[72ch]">
        The expected outcomes are the runs&apos; majority, and run {(sim.canonical ?? 0) + 1} breaks
        ties, executed in the sandbox on {sim.scenarios.length} records: {mixLine(sim)}. Variance
        never changes the contract: a re-run makes a new simulation, and this version stays pinned
        to {contract.simulation_id}.
      </p>
    </>
  );
}
