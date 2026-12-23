"use client";

// The approve card on a CR with no seeded examples (ADR 0012 §8.2),
// the generic Simulate tab's slot, last: PROTOLAB's statement, the parameters it
// rests on with their sources, the scenarios left out because the runs disagree, and Approve, pinned
// to the fingerprint and the simulation on screen. Only the requirement owner approves; anyone else
// sees who does, with no disabled control. Approve waits, saying why, while PROTOLAB runs, after a
// failed run, while a question LOGIQ asked is open, or while a contract that closed since the
// snapshot waits for Run again (ADR 0015 §3: its 409 shows inline under the footer). When a signed
// contract's cases change, a dashed note lists them before Approve. Once approved: the contract PACTIQ built; but
// approved with no live contract (superseded when a signer joined), it asks again, saying why.
import { useEffect } from "react";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter } from "@/ui/card";
import { cn } from "@/ui/cn";
import { InheritedNote } from "@/features/simulate/components/InheritedNote";
import { baselinesOf, changedOf } from "@/features/simulate/inherited";
import type { CrSimulation } from "@/features/simulate/schemas";
import {
  againLine,
  approvalView,
  footerWords,
  isStaleRefusal,
  refusalWords,
} from "../approve-generic";
import { sectionId } from "@/features/simulate/two-runs";
import { APPROVE_ID } from "../stage";
import { useApproveSimulation, useMe } from "../hooks";
import type { Cr } from "../schemas";
import { ApproveHeader } from "./ApproveHeader";
import { ApprovedCard } from "./ApprovedCard";
import { LeftOutLine } from "./LeftOutLine";
import { ParamList } from "./ParamList";
import { StaleRefusal } from "./StaleRefusal";
import { StaleSnapshot } from "./StaleSnapshot";

const WHY_ID = "approve-generic-why";

/** Untitled (in Simulate's Approve section), the card itself takes focus after Approve, named by the
 * section's heading. */
const focusTarget = (untitled?: boolean) =>
  untitled
    ? { id: APPROVE_ID, tabIndex: -1, role: "group", "aria-labelledby": sectionId("approve") }
    : {};

type Props = {
  cr: Cr;
  sim: CrSimulation;
  stale: boolean;
  running: boolean;
  /** In Simulate's Approve section (a two-run row), whose heading names it: the card takes focus
   * itself, with no title of its own. */
  untitled?: boolean;
};

export function ApproveGenericCard({ cr, sim, stale, running, untitled }: Props) {
  const me = useMe();
  const approve = useApproveSimulation(cr.id);
  const owner = me !== null && me === cr.owner.id;
  // Approved on this page, before the CR is read again (the card is keyed by simulation, SimulateTab).
  const justApproved = approve.isSuccess;
  // Approve moves focus to its result (the design's §6).
  useEffect(() => {
    if (justApproved) document.getElementById(APPROVE_ID)?.focus();
  }, [justApproved]);
  // No logic found: its card says what to do; there's nothing to approve (the design hides this card).
  if (sim.state === "no_logic" && !running) return null;
  // A new run under way (after Keep or Re-run) is a new behaviour to approve. Approved with no live
  // contract (a signer joined and the version was superseded) asks again: only Approve builds the next.
  const view = approvalView(cr, sim, justApproved);
  if (!running && view === "approved")
    return <ApprovedCard cr={cr} sim={sim} owner={owner} headingId={APPROVE_ID} />;
  const fingerprint = cr.fingerprint;
  const { why, line } = footerWords(cr, sim, { owner, stale, running });
  return (
    <Card {...focusTarget(untitled)}>
      <ApproveHeader untitled={untitled} owner={owner} name={cr.owner.display_name} />
      <CardBody className={cn(untitled && "pt-card-y")}>
        <StaleSnapshot cr={cr} owner={owner} />
        {view === "again" && <p className="max-w-[62ch]">{againLine(cr, owner)}</p>}
        {sim.statement ? (
          <p className="text-title max-w-[62ch] font-medium">{sim.statement}</p>
        ) : (
          <p className="text-ink-muted max-w-[62ch]">
            PROTOLAB states the behaviour in a sentence or two when its runs finish.
          </p>
        )}
        <ParamList params={sim.params} />
        {baselinesOf(sim)
          .filter((b) => changedOf(b).length > 0)
          .map((b) => (
            <InheritedNote key={b.anchor} baseline={b} />
          ))}
        <LeftOutLine sim={sim} />
        {approve.isError && !isStaleRefusal(approve.error) && (
          <Banner tone="danger" title="Not approved">
            <p>{refusalWords(approve.error)}</p>
          </Banner>
        )}
      </CardBody>
      <CardFooter>
        <span id={WHY_ID} className="text-meta text-ink-muted max-w-[60ch]">
          {line}
        </span>
        {owner && (
          <Button
            variant="primary"
            aria-describedby={WHY_ID}
            isDisabled={why !== null}
            isPending={approve.isPending}
            onPress={() => {
              if (fingerprint) approve.mutate({ fingerprint, simulation_id: sim.id });
            }}
          >
            Approve the behaviour
          </Button>
        )}
        <StaleRefusal error={approve.error} />
      </CardFooter>
    </Card>
  );
}
