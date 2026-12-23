// Where the records came from (DESIGN.md, Provenance badge): one badge per source, then the mix in
// words, "11 records: 6 from IQ Revenue Plan, 3 from uat-db and 2 generated", counted from the
// scenarios in the order the API lists them, and that values for the proposed structure are generated.
import { mixLine, provenanceOf } from "@/features/contract/helpers";
import { ProvenanceBadge } from "@/ui/provenance-badge";
import type { CrSimulation } from "../schemas";

export function ProvenanceLine({ sim }: { sim: CrSimulation }) {
  const seen = new Map<string, ReturnType<typeof provenanceOf>>();
  for (const s of sim.scenarios) {
    const p = provenanceOf(s, sim.systems);
    seen.set(`${p.kind}:${p.from}`, p);
  }
  const n = sim.scenarios.length;
  const proposed = sim.record_schema?.fields.some((f) => f.proposed);
  if (!n) return null;
  return (
    <p className="text-meta text-ink-muted flex flex-wrap items-center gap-x-2 gap-y-1">
      {[...seen].map(([key, p]) => (
        <ProvenanceBadge key={key} kind={p.kind} from={p.from} />
      ))}
      <span>
        {n} {n === 1 ? "record" : "records"}: {mixLine(sim)}.
        {proposed && " Values for the proposed structure are generated on every record."}
      </span>
    </p>
  );
}
