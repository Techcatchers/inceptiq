// The approve card once this simulation is approved (the generic-simulate design): when,
// who (for anyone but the owner), then what PACTIQ did: the contract version it built, and whether
// anyone signs it, read from the contract (none at this risk level, signed, or its signers next). Open
// the contract goes to the Contract page. Its heading takes focus after Approve.
import { formatClock } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { contractHref } from "@/features/contract/helpers";
import { useContract } from "@/features/contract/hooks";
import type { CrSimulation } from "@/features/simulate/schemas";
import { outcomeLine } from "../approve-generic";
import type { Cr } from "../schemas";

type Props = {
  cr: Cr;
  sim: CrSimulation;
  owner: boolean;
  /** The heading's id, focused after Approve. */
  headingId: string;
};

export function ApprovedCard({ cr, sim, owner, headingId }: Props) {
  const contract = useContract(cr.id);
  // The CR may not be read again yet just after Approve: its approval then shows without a time.
  const approval = cr.behaviour_approval?.simulation_id === sim.id ? cr.behaviour_approval : null;
  const name = approval?.by.display_name ?? cr.owner.display_name;
  return (
    <Card>
      <CardHeader>
        <AgentMark agent="PACTIQ" />
        <CardTitle id={headingId} tabIndex={-1}>
          {owner ? "You approved the behaviour" : "Behaviour approved"}
        </CardTitle>
        {approval && (
          <StatusLabel tone="ok" className="text-meta ml-auto">
            Approved · {formatClock(approval.at)}
          </StatusLabel>
        )}
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          {owner ? "" : `${name} approved it. `}
          {outcomeLine(cr, sim, contract.data)}
        </p>
      </CardBody>
      {cr.contract_version !== null && (
        <CardFooter className="justify-end">
          <ButtonLink variant="secondary" href={contractHref(cr.id)}>
            Open the contract
          </ButtonLink>
        </CardFooter>
      )}
    </Card>
  );
}
