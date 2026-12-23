// For you's card for a simulation that finished but didn't hold:
// there's nothing to approve yet, and Run again is the
// stage's, at the top, so the card has no button. Its figures are the API's (runs that finished, of
// how many); the reason the runs failed is on Simulate.
import { formatExact, formatRelative } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TriangleAlert } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import type { Card as ForYouCard } from "../schemas";

type Props = { card: Extract<ForYouCard, { kind: "unheld" }>; crId: string; focus: boolean };

function why(card: Props["card"]): string {
  return card.reason === "too_few_runs"
    ? `Only ${String(card.finished)} of PROTOLAB's ${String(card.runs)} runs finished, so there's nothing to approve yet.`
    : "PROTOLAB's runs finished but no case had two of them agree, so there's nothing to approve yet.";
}

export function UnheldCard({ card, crId, focus }: Props) {
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <span
          aria-hidden="true"
          className="bg-surface-muted grid size-8 shrink-0 place-items-center rounded-md"
        >
          <TriangleAlert className="text-warning size-4" />
        </span>
        <CardTitle className="flex-[1_1_16rem] text-balance">
          The simulation didn&apos;t hold
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{why(card)} Run again is at the top of the page.</p>
        <p className="text-meta text-ink-muted">
          <TextLink href={crHref(crId, "simulate")}>See why on Simulate</TextLink>
          {" · "}
          <span translate="no">{card.simulation_id}</span>
          {" · "}
          <time dateTime={card.at} title={formatExact(card.at)}>
            {formatRelative(card.at)}
          </time>
        </p>
      </CardBody>
    </Card>
  );
}
