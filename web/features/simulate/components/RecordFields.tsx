"use client";

// A scenario's record in Show runs: each field with its value as shown and, for a field of the
// proposed structure, the "proposed · generated" tag; then where the record came from. Untrusted
// values: shown as text.
import { formatFigure } from "@/lib/numbers";
import { outputLabel, provenanceOf } from "@/features/contract/helpers";
import { ExactValue } from "@/ui/exact-value";
import { FieldProvenance, ProvenanceBadge } from "@/ui/provenance-badge";
import { useSimulateView } from "../context";
import type { RecordField, Scenario } from "../schemas";

export function RecordFields({ scenario: s }: { scenario: Scenario }) {
  const { sim } = useSimulateView();
  const record = s.record ?? {};
  const from = provenanceOf(s, sim.systems);
  const schema = sim.record_schema?.fields ?? [];
  const named: RecordField[] = schema.length
    ? schema
    : Object.keys(record)
        .filter((k) => k !== "id")
        .map((name) => ({ name, type: "str" }));
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] content-start gap-x-4 gap-y-1">
      {named.map((f) => (
        <div key={f.name} className="contents">
          <dt className="text-meta text-ink-muted pt-0.5">{outputLabel(f.name)}</dt>
          <dd className="flex min-w-0 flex-wrap items-center gap-1.5 break-words">
            <ExactValue {...formatFigure(record[f.name] ?? null, f.unit)} />
            {f.proposed && <FieldProvenance proposed={f.proposed} />}
          </dd>
        </div>
      ))}
      <dt className="text-meta text-ink-muted pt-0.5">Source</dt>
      <dd>
        <ProvenanceBadge kind={from.kind} from={from.from} />
      </dd>
    </dl>
  );
}
