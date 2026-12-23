// Simulate for anyone but the requirement owner and those who see commission expense (ExpenseCard): who
// approves, and where it stands.
import { formatClock } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import type { Behaviour } from "../engine-schemas";
import type { Cr } from "../schemas";

export function OnlookerCard({ cr, behaviour }: { cr: Cr; behaviour: Behaviour }) {
  const owner = cr.owner.display_name;
  const { approval } = behaviour;
  return (
    <Card variant="muted">
      <CardHeader>
        <CardTitle>{approval ? "Behaviour approved" : "Nothing to sign yet"}</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          {approval
            ? `${approval.by.display_name} approved it at ${formatClock(approval.at)}. The sign-off people of each department involved sign the contract next.`
            : `${owner}, the requirement owner, approves the behaviour first. Then the sign-off people of each department involved sign the contract.`}
        </p>
      </CardBody>
    </Card>
  );
}
