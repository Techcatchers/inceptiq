// Every blocking decision is in (the cr-stage-cta design, For you): how many were answered,
// what approving builds and who signs, and where to approve. The card has no button: Approve is
// committed on Simulate, under the results, and the stage's Review in Simulate, at the top, goes
// there. Someone else sees who approves next. Once approved: who approved it and when.
import { formatExact, formatRelative } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { useMe } from "../hooks";
import type { Cr, Card as ForYouCard } from "../schemas";

type Props = {
  card: Extract<ForYouCard, { kind: "approve_behaviour" }>;
  focus: boolean;
  owner: Cr["owner"] | undefined;
};

function title(approved: boolean, mine: boolean, owner: string) {
  if (approved) return "Behaviour approved";
  return mine ? "Every decision is in" : `${owner} approves the behaviour next`;
}

export function ApproveBehaviourCard({ card, focus, owner }: Props) {
  const me = useMe();
  const { approval } = card;
  const mine = Boolean(me && me === owner?.id);
  const name = owner?.display_name ?? "The requester";
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>{title(Boolean(approval), mine, name)}</CardTitle>
        <StatusLabel tone="ok" className="text-meta ml-auto">
          {card.decided} of {card.total} decisions answered
        </StatusLabel>
      </CardHeader>
      <CardBody>
        {approval ? (
          <p className="max-w-[62ch]">
            {approval.by.display_name} approved it{" "}
            <time dateTime={approval.at} title={formatExact(approval.at)}>
              {formatRelative(approval.at)}
            </time>
            . The departments involved sign the contract next.
          </p>
        ) : mine ? (
          <>
            <p className="max-w-[62ch]">
              Approving pins the behaviour PROTOLAB simulated on {card.example_id} and builds the
              contract, which the departments involved sign.
            </p>
            <p className="text-meta text-ink-muted max-w-[62ch]">
              You approve on Simulate, under the results:{" "}
              <strong className="text-ink font-medium">Review in Simulate</strong>, at the top,
              takes you there.
            </p>
          </>
        ) : (
          <p className="max-w-[62ch]">
            Once {name} approves, the contract goes to the departments involved to sign. You can
            read what PROTOLAB found on Simulate.
          </p>
        )}
      </CardBody>
    </Card>
  );
}
