"use client";

// Sofia's card on Simulate (the simulate-contract design): the behaviour in plain words, what
// it pays the hero deal, the decisions behind it, and Approve, pinned to the fingerprint she saw. Only
// the requirement owner approves (the API answers 403 for anyone else, and 409 once the behaviour has
// moved on, which reloads it). Approve waits while the engine's last run failed. Approved with no live
// contract (the stage's row 14a: superseded when a signer joined), `again` says why and Approve
// returns, as on the generic card.
import { useRef } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { Banner } from "@/ui/banner";
import { Button, ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { ShowMore } from "@/ui/show-more";
import { StatusLabel } from "@/ui/status-label";
import type { Behaviour } from "../engine-schemas";
import { crHref, shortFingerprint, unpricedLine } from "../helpers";
import { BehaviourPays } from "./BehaviourPays";
import { useApprove } from "../hooks";
import { DecisionList } from "./DecisionList";
import { APPROVE_ID } from "../stage";

function failure(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return `Only the requirement owner approves the behaviour. ${error.message}`;
  }
  if (error instanceof ApiError && error.status === 409) {
    // Either the fingerprint moved on or a decision is unpriced: the API says which, and the card
    // now shows the current behaviour.
    return `${error.message.replace(/\.$/, "")}. It wasn't approved; what's shown now is the current behaviour.`;
  }
  return messageOf(error);
}

const ARCHIVED = "Archived: no one approves while it's archived";
const STALE = "Approve waits for a fresh engine run";
const APPROVED = "Behaviour approved. The departments involved sign the contract next.";

/** Why Approve waits: a decision answered in words, the archive, or a failed engine run. */
function heldBy(behaviour: Behaviour, { archived, stale }: { archived: boolean; stale: boolean }) {
  const why = unpricedLine(behaviour.unpriced);
  if (why) return why;
  if (archived) return ARCHIVED;
  return stale ? STALE : null;
}

export function ApproveCard({
  crId,
  behaviour,
  stale,
  archived,
  again,
}: {
  crId: string;
  behaviour: Behaviour;
  /** The engine's last run failed: approving waits for a fresh one. */
  stale: boolean;
  /** Nobody approves while it's archived. */
  archived: boolean;
  /** Approved, but no contract is live: why, and that approving again builds the next version. */
  again: string | null;
}) {
  const approve = useApprove(crId);
  const announce = useRef<HTMLParagraphElement>(null);
  // Approving again: the card is the Approve card, its first line the reason.
  const approval = again ? null : behaviour.approval;
  const held = heldBy(behaviour, { archived, stale });
  return (
    <Card>
      <CardHeader>
        <CardTitle id={APPROVE_ID} tabIndex={-1}>
          {approval ? "You approved the behaviour" : "Approve the behaviour"}
        </CardTitle>
        {approval && (
          <StatusLabel tone="ok" className="text-meta ml-auto">
            Approved · {formatClock(approval.at)}
          </StatusLabel>
        )}
      </CardHeader>
      <CardBody>
        {again && <p className="max-w-[62ch]">{again}</p>}
        <p className="text-title max-w-[62ch] font-medium">
          {behaviour.statement ??
            "PROTOLAB hasn't written the behaviour in words yet; the decisions below define it."}
        </p>
        <BehaviourPays behaviour={behaviour} />
        <ShowMore label="The decisions it's built from">
          <DecisionList decisions={behaviour.decisions} />
        </ShowMore>
        {approve.isError && (
          <Banner tone="danger" title="Not approved">
            <p>{failure(approve.error)}</p>
          </Banner>
        )}
        <p ref={announce} role="status" className="sr-only">
          {approve.isSuccess && APPROVED}
        </p>
      </CardBody>
      <CardFooter>
        <span id="approve-why" className="text-meta text-ink-muted">
          {held ??
            `Approving pins it to fingerprint ${shortFingerprint(behaviour.fingerprint)}. The departments involved sign next.`}
        </span>
        {!approval && (
          <span className="flex flex-wrap gap-2">
            <ButtonLink variant="secondary" href={crHref(crId, "conversation")}>
              Ask for a change
            </ButtonLink>
            <Button
              variant="primary"
              aria-describedby="approve-why"
              isDisabled={held !== null}
              isPending={approve.isPending}
              onPress={() => {
                approve.mutate(behaviour.fingerprint, {
                  onSuccess: () =>
                    announce.current?.closest<HTMLElement>("[role=tabpanel]")?.focus(),
                });
              }}
            >
              Approve the behaviour
            </Button>
          </span>
        )}
      </CardFooter>
    </Card>
  );
}
