// The empty state: PROTOLAB hasn't started a simulation for this request (the API's 404).
import { Card, CardBody } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";

export function NotStartedCard() {
  return (
    <Card>
      <CardBody className="pt-card-y">
        <EmptyState title="PROTOLAB hasn't simulated this request yet">
          It starts once LOGIQ has read the request and the code, and every blocking question is
          answered. Then it writes each system&apos;s logic today and after the change, and runs it
          on records in the sandbox, on two runs, each on its own model, and an evaluator scores
          both.
        </EmptyState>
      </CardBody>
    </Card>
  );
}
