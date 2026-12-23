// The CR's Contract tab (the simulate-contract design): one summary card for the contract
// page, the page's only way in. PACTIQ builds the contract at the owner's approval of a simulated
// behaviour (ADR 0012 §8.2); a seeded engine approval builds none. Above it, the answers that still
// wait for their department's approval (ADR 0010 §3).
import { formatClock } from "@/lib/dates";
import { Button, ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { contractHref } from "@/features/contract/helpers";
import { crHref } from "../helpers";
import type { Cr } from "../schemas";
import { UnapprovedCard } from "./UnapprovedCard";

function titleOf(cr: Cr | undefined): string {
  if (cr?.contract_version != null) return `Contract v${String(cr.contract_version)}`;
  return cr?.behaviour_approval ? "The contract comes next" : "No contract yet";
}

export function ContractTab({ cr }: { cr: Cr | undefined }) {
  const approval = cr?.behaviour_approval;
  const version = cr?.contract_version;
  return (
    <>
      {cr && <UnapprovedCard cr={cr} />}
      <Card variant="muted">
        <CardHeader>
          <CardTitle>{titleOf(cr)}</CardTitle>
        </CardHeader>
        <CardBody>
          <p className="max-w-[62ch]">
            {approval
              ? `${approval.by.display_name} approved the behaviour at ${formatClock(approval.at)}. ${version != null ? `PACTIQ built contract v${String(version)} from it, for its signers to sign.` : "No contract is built from a seeded example's approval."}`
              : "The contract is drafted once the requirement owner approves a behaviour."}{" "}
            {cr && !approval && (
              <TextLink href={crHref(cr.id, "simulate")}>Compare the readings</TextLink>
            )}
          </p>
        </CardBody>
        <CardFooter>
          {cr && version != null ? (
            <ButtonLink variant="secondary" href={contractHref(cr.id)}>
              Open the contract
            </ButtonLink>
          ) : (
            <>
              <span id="contract-why" className="text-meta text-ink-muted">
                There&apos;s no contract yet
              </span>
              <Button variant="secondary" isDisabled aria-describedby="contract-why">
                Open the contract
              </Button>
            </>
          )}
        </CardFooter>
      </Card>
    </>
  );
}
