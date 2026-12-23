// Decisions: each decision in force when this version was built, what it
// answered, who decided it and when (or the request it was reused from), and the scenarios that
// exercise it. They're peers, so none is the focus card.
import { formatDayTime } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { useContractView } from "../context";
import { personName } from "../helpers";
import { DecisionTags } from "./DecisionTags";

export function DecisionsTab() {
  const { contract, people } = useContractView();
  if (contract.decisions.length === 0)
    return (
      <EmptyState title="No decisions in this version">
        The behaviour was approved as the request states it, with nothing LOGIQ had to ask.
      </EmptyState>
    );
  return (
    <>
      <p className="text-meta text-ink-muted">
        Each decision in force when v{contract.version} was built, with who made it and when.
      </p>
      {contract.decisions.map((d) => (
        <Card key={d.id}>
          <CardHeader>
            <DecisionTags labels={[d.label]} />
            <CardTitle as="h2">{d.value}</CardTitle>
          </CardHeader>
          <CardBody>
            <p className="text-ink-muted max-w-[72ch]">{d.question}</p>
            <p className="text-meta text-ink-muted flex flex-wrap gap-x-2">
              <span>
                {d.reused_from
                  ? `Reused from ${d.reused_from}`
                  : (personName(people, d.decided_by) ?? "Nobody on record")}
              </span>
              <span>· {formatDayTime(d.decided_at)}</span>
              {d.exercised_by.length > 0 && <span>· exercised by {d.exercised_by.join(", ")}</span>}
            </p>
            {d.sources.length > 0 && (
              <ul className="text-meta text-ink-muted grid gap-0.5">
                {d.sources.map((src) => (
                  <li key={src} className="break-words">
                    {src}
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      ))}
    </>
  );
}
