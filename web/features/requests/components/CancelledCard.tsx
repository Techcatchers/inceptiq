"use client";

// For you after LOGIQ was stopped (ADR 0008 §6): who stopped it, when and after how long, and that
// nothing more is spent. For the owner and admins it's the focus card, pointing at the stage's Edit
// request and Run again as written, at the top (the cr-stage-cta design: the card has no
// button); while they edit the request above, it says so instead. Everyone else gets a plain card
// naming who can restart it.
import { formatExact, formatRelative } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { firstName } from "../helpers";
import { stoppedBy, stoppedNext, stoppedTitle } from "../run";
import type { Cr } from "../schemas";
import { RUN_CARD_ID, type RunControl } from "../useRunControl";

type Props = { cr: Cr; me: string | null; ctl: RunControl };

export function CancelledCard({ cr, me, ctl }: Props) {
  const { run } = cr;
  const steers = run.can_run_again || run.can_edit;
  const who = stoppedBy(cr, me);
  return (
    <Card id={RUN_CARD_ID} tabIndex={-1} variant={steers ? "focus" : "default"}>
      <CardHeader>
        <AgentMark agent="LOGIQ" />
        <CardTitle>{stoppedTitle(run.stage)}</CardTitle>
        <StatusLabel tone="stopped" className="text-meta ml-auto">
          Cancelled
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          {who && (
            <>
              Cancelled by {who.by}{" "}
              <time dateTime={who.at} title={formatExact(who.at)}>
                {formatRelative(who.at)}
              </time>
              {who.tail}.{" "}
            </>
          )}
          {stoppedNext(cr, firstName(cr.owner.display_name))}
        </p>
        {ctl.editing && (
          <p>You&apos;re editing the request above. Save and run when it&apos;s ready.</p>
        )}
      </CardBody>
    </Card>
  );
}
