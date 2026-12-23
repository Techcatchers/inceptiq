"use client";

// Overview: what the person looking at it needs to do first (sign,
// who it waits on, the requester's sign-off hold, or the checks to fix), what it changes in the signed
// contracts it follows (ADR 0015 §5), then the approved behaviour, the systems this change touches,
// how the change flows, and how sure the simulation is.
import { useEffect, useState } from "react";
import { useMe } from "@/features/requests/hooks";
import { useContractView } from "../context";
import { heldBy } from "../inherits";
import { BehaviourCard } from "./BehaviourCard";
import { ChecksCard } from "./ChecksCard";
import { FlowCard } from "./FlowCard";
import { HoldCard } from "./HoldCard";
import { InheritsCard } from "./InheritsCard";
import { CONTRACT_TITLE, FOCUS_CARD } from "./layout";
import { SignCard } from "./SignCard";
import { SignOutcome } from "./SignOutcome";
import { SimulationCard } from "./SimulationCard";
import { SystemsTouchedCard } from "./SystemsTouchedCard";
import { WaitingCard } from "./WaitingCard";

export function OverviewTab() {
  const { contract, cr, signing, focus, clearFocus } = useContractView();
  const me = useMe();
  // Outlives the hold card, which goes once the run supersedes the version.
  const [said, say] = useState("");
  const signs = Boolean(contract.can_sign) || signing.held !== null;
  const inSignOff = contract.status === "in_sign_off";
  // The close holds only on the API's signal (its `waiting_on` item, ADR 0015 §3), never on
  // `stale_baselines` alone: the requester's to resolve; signers see it in the Waiting card.
  const holds = inSignOff && heldBy(contract) !== null && me !== null && me === cr?.owner.id;
  // After a signature: the new focus card's heading, or the title when there's none.
  useEffect(() => {
    if (focus !== FOCUS_CARD) return;
    (document.getElementById(FOCUS_CARD) ?? document.getElementById(CONTRACT_TITLE))?.focus();
    clearFocus();
  }, [focus, clearFocus, contract]);
  return (
    <>
      <p role="status" className="sr-only">
        {said}
      </p>
      <SignOutcome />
      {signs && <SignCard />}
      {!signs &&
        inSignOff &&
        (holds ? (
          <HoldCard
            onStarted={() => {
              say("Running PROTOLAB again");
            }}
          />
        ) : (
          <WaitingCard />
        ))}
      {contract.status === "signed" && <ChecksCard />}
      {contract.inherits.map((e) => (
        <InheritsCard key={`${e.cr}:${String(e.version)}:${e.system}`} entry={e} />
      ))}
      <BehaviourCard />
      <SystemsTouchedCard />
      <FlowCard />
      <SimulationCard />
    </>
  );
}
