// A decision on this request: its label, what was decided, by whom and when, or the request it was
// reused from (don't ask twice). One the requester stated reads "D1 is stated", not yet approved by
// its department (ADR 0010 §3).
import { formatClock, formatDate } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import type { Card as ForYouCard } from "../schemas";
import { StatedLine } from "./StatedLine";

type Props = { card: Extract<ForYouCard, { kind: "decided" }>; focus: boolean };

export function DecidedCard({ card, focus }: Props) {
  const { decision } = card;
  const by = decision.by ? ` by ${decision.by.display_name}` : "";
  const { awaiting } = decision;
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>
          <span className="font-mono">{card.label}</span> is {awaiting ? "stated" : "decided"}
        </CardTitle>
        {awaiting ? (
          <StatusLabel tone="stated" className="text-meta ml-auto">
            Not yet approved
          </StatusLabel>
        ) : (
          <StatusLabel tone="ok" className="text-meta ml-auto">
            {decision.reused_from ? `Reused · ${decision.id}` : decision.id}
          </StatusLabel>
        )}
      </CardHeader>
      <CardBody>
        <p>{decision.value}</p>
        {awaiting ? (
          <StatedLine decision={{ ...decision, awaiting }} withTime />
        ) : (
          <p className="text-meta text-ink-muted">
            {decision.reused_from
              ? `Decided on ${decision.reused_from}${by}, ${formatDate(decision.at)}`
              : `${decision.by?.display_name ?? "Recorded"} · ${formatClock(decision.at)}`}
          </p>
        )}
      </CardBody>
    </Card>
  );
}
