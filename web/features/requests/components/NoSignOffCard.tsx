"use client";

// For the requester: a department in play has nobody who signs off in this project (ADR 0014 §4), so
// its questions weren't asked (or its stated answers can't be approved), nobody else is asked in
// their place, and nobody can sign for it. Admins add someone in the Business profile; then "Ask
// again" routes the questions anew (reroute_cr, owner only).
import { useCanEdit } from "@/lib/auth/can";
import { messageOf } from "@/lib/api/client";
import { Button, ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { useReroute } from "../hooks";
import { andList } from "../question-words";
import type { Card as ForYouCard } from "../schemas";

type Props = {
  card: Extract<ForYouCard, { kind: "no_sign_off" }>;
  crId: string;
  focus: boolean;
  /** Archived: nothing is asked while it's paused, so there's no Ask again. */
  archived?: boolean;
};

/** What waits on the department, and what that means. */
function body(card: Props["card"]): string {
  const dept = card.department.name;
  const labels = card.question_labels;
  const waits =
    labels.length > 0
      ? `${andList(labels)} ${labels.length > 1 ? "wait" : "waits"} on ${dept}, so nobody was asked. Nobody else is asked in their place.`
      : "";
  const signs = card.unsigned
    ? `${dept} is involved in this request, and nobody can sign for it.`
    : "";
  return [waits, signs].filter(Boolean).join(" ");
}

export function NoSignOffCard({ card, crId, focus, archived }: Props) {
  const reroute = useReroute(crId);
  const admin = useCanEdit("Settings");
  const dept = card.department.name;
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>{dept} has no one who signs off</CardTitle>
        <StatusLabel tone="stated" className="text-meta ml-auto">
          Not asked
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          {body(card)}{" "}
          {admin
            ? `Add someone who signs off for ${dept} in the business profile, then ask again.`
            : `Ask an admin to add someone who signs off for ${dept}, then ask again.`}
        </p>
        {reroute.isError && (
          <p role="alert" className="text-danger">
            Not asked again: {messageOf(reroute.error)}
          </p>
        )}
      </CardBody>
      <CardFooter>
        {admin && (
          <ButtonLink variant="secondary" href="/settings/profile/">
            Add someone who signs off
          </ButtonLink>
        )}
        {card.question_labels.length > 0 && !archived && (
          <Button
            variant="secondary"
            isPending={reroute.isPending}
            onPress={() => {
              reroute.mutate();
            }}
          >
            Ask again
          </Button>
        )}
      </CardFooter>
    </Card>
  );
}
