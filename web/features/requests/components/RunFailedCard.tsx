// LOGIQ didn't finish (ADR 0004 §4): the failure is a fact on the ledger, the request stays where it
// was. The card keeps its words and points at the stage's Try again, at the top (the
// cr-stage-cta design): it has no button of its own.
import { formatExact, formatRelative } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { useMe } from "../hooks";
import type { Cr, Card as ForYouCard } from "../schemas";

type Props = {
  card: Extract<ForYouCard, { kind: "run_failed" }>;
  owner: Cr["owner"] | undefined;
  /** Archived: nothing restarts until it's unarchived, so the card doesn't say who restarts it. */
  archived?: boolean;
};

export function RunFailedCard({ card, owner, archived }: Props) {
  const me = useMe();
  const mine = Boolean(me && me === owner?.id);
  return (
    <Card variant="focus">
      <CardHeader>
        <CardTitle>LOGIQ didn&apos;t finish</CardTitle>
        <StatusLabel tone="bad" className="text-meta ml-auto">
          Failed ·{" "}
          <time dateTime={card.at} title={formatExact(card.at)}>
            {formatRelative(card.at)}
          </time>
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          {card.error_kind === "model_auth"
            ? "INCEPTIQ's sign-in to its AI models has expired or was refused, so no model could answer. Whoever runs INCEPTIQ needs to renew it."
            : `The run stopped (${card.error_kind.replaceAll("_", " ")}).`}{" "}
          Your request is kept as it was, and nothing was sent to anyone.
        </p>
        {!archived && (
          <p className="text-meta text-ink-muted max-w-[62ch]">
            {mine
              ? "Try again or Edit request, at the top, starts it again."
              : `${owner?.display_name ?? "The requester"} can start it again.`}
          </p>
        )}
      </CardBody>
    </Card>
  );
}
