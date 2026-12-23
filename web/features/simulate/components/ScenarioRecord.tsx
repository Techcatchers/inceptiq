// A scenario's Record cell: where its record came from (the provenance badge), on a two-run row whose
// case it is ("Run 2's case", a flat tag titled "Written by Run 2"), then the record's ID.
import { provenanceOf } from "@/features/contract/helpers";
import { FlatTag } from "@/ui/flat-tag";
import { ProvenanceBadge } from "@/ui/provenance-badge";
import { Td } from "@/ui/table";
import { useSimulateView } from "../context";
import type { Scenario } from "../schemas";
import { caseTag } from "../two-runs";

export function ScenarioRecord({ scenario: s, two }: { scenario: Scenario; two: boolean }) {
  const { sim } = useSimulateView();
  const from = provenanceOf(s, sim.systems);
  const key = typeof s.record?.id === "string" ? s.record.id : null;
  const tag = two ? caseTag(s.by) : null;
  return (
    <Td label="Record">
      <span className="grid justify-items-start gap-0.5">
        <ProvenanceBadge kind={from.kind} from={from.from} />
        {tag && (
          <FlatTag quiet title={`Written by ${tag.replace("'s case", "")}`}>
            {tag}
          </FlatTag>
        )}
        {key && (
          <code translate="no" className="text-meta text-ink-muted font-mono">
            {key}
          </code>
        )}
      </span>
    </Td>
  );
}
