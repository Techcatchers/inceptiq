"use client";

// The sign-off hold (ADR 0015 §3; the approved change-this design, screens 18 and 19): the
// Overview's focus card for the requester while a contract that closed since the snapshot holds this
// version's close. PROTOLAB's mark, why it can't close, what Run again resets, and Run again (the
// view's one primary, when `can_rerun`), confirmed in place in a second footer: Keep waiting or Run
// again; focus returns to Run again, and the Overview announces the run. Without `can_rerun` (or the
// pinned simulation) it says where Run again is. Signers see the hold as a row of the Waiting card.
import { useRef, useState } from "react";
import { When } from "@/features/requests/components/When";
import { crHref } from "@/features/requests/helpers";
import { messageOf } from "@/lib/api/client";
import { AgentMark } from "@/ui/agent-mark";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { RefreshCw } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { useContractView } from "../context";
import { useHoldRerun } from "../hooks";
import { holdWords } from "../inherits";
import { HoldConfirm } from "./HoldConfirm";
import { FOCUS_CARD } from "./layout";

export function HoldCard({ onStarted }: { onStarted: () => void }) {
  const { id, contract, sim } = useContractView();
  const { rerun, start } = useHoldRerun(id, onStarted);
  const can = sim?.can_rerun === true;
  const trigger = useRef<HTMLButtonElement>(null);
  const [confirming, setConfirming] = useState(false);
  const { names, one, last, v, allIn } = holdWords(contract);
  return (
    <Card variant="focus">
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle id={FOCUS_CARD} tabIndex={-1}>
          {names} {one ? "was" : "were"} approved since you simulated
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[68ch]">
          {allIn ? `Every signature is in, but contract ${v}` : `Contract ${v}`} can&apos;t close
          yet. {one ? `${names}'s contract` : `Their contracts`} closed{" "}
          {last && <When at={last.closed_at} />}, after this request was simulated, and this request
          changes the same code: closing now would leave two contracts in force for it.
        </p>
        <p className="max-w-[68ch]">
          <strong className="font-medium">Run again</strong> to include {names}&apos;s cases.
          Contract {v} is then superseded, its signatures reset, and the request goes back to
          business review for you to approve again.
        </p>
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted max-w-[60ch]">
          {can ? (
            "Run again calls the models again, and usually takes 15 to 27 minutes."
          ) : (
            <>
              Run again from{" "}
              <TextLink href={crHref(id, "simulate")} className="text-meta">
                Simulate
              </TextLink>
              .
            </>
          )}
        </span>
        {can && !confirming && (
          <Button
            ref={trigger}
            variant="primary"
            isPending={rerun.isPending}
            onPress={() => {
              rerun.reset();
              setConfirming(true);
            }}
          >
            <RefreshCw aria-hidden="true" />
            Run again
          </Button>
        )}
        {rerun.isError && (
          <p role="alert" className="text-meta text-danger basis-full">
            {messageOf(rerun.error)}
          </p>
        )}
      </CardFooter>
      {confirming && (
        <HoldConfirm
          v={v}
          names={names}
          trigger={trigger}
          onCancel={() => {
            setConfirming(false);
          }}
          onConfirm={() => {
            setConfirming(false);
            start();
            // The trigger renders again in the confirm's place, pending.
            requestAnimationFrame(() => trigger.current?.focus());
          }}
        />
      )}
    </Card>
  );
}
