// The approved behaviour: PROTOLAB's statement as approved, who approved it, when
// and on which simulation, and when PACTIQ built this version.
import { formatDayTime } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { useContractView } from "../context";
import { AssumedParams } from "./AssumedParams";

export function BehaviourCard() {
  const { contract, cr } = useContractView();
  const approval = cr?.behaviour_approval;
  return (
    <Card>
      <CardHeader>
        <CardTitle>The approved behaviour</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="text-title max-w-[62ch] text-pretty">{contract.statement}</p>
        <AssumedParams />
        <dl className="divide-hairline grid divide-y">
          {approval && (
            <div className="grid gap-x-6 gap-y-0.5 py-2 sm:grid-cols-[8rem_1fr]">
              <dt className="text-ink-muted">Approved by</dt>
              <dd>
                {approval.by.display_name}, requirement owner · {formatDayTime(approval.at)} · on{" "}
                {contract.simulation_id}
              </dd>
            </div>
          )}
          <div className="grid gap-x-6 gap-y-0.5 py-2 sm:grid-cols-[8rem_1fr]">
            <dt className="text-ink-muted">Built</dt>
            <dd>By PACTIQ · {formatDayTime(contract.created_at)}</dd>
          </div>
        </dl>
      </CardBody>
    </Card>
  );
}
