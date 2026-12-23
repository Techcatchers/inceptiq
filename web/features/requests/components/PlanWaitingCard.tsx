// A planning-only project's What changes behind the scenes before any model's line items are in
// (ADR 0016 §7): the areas card's waiting states in the models' words, so no code words show and the
// card sits where the models' cards come. While it explores, LOGIQ's mark and "LOGIQ is linking your
// words to the models" with a motion-safe spinner, polite; once it finished with none chosen, a line.
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { LoaderCircle } from "@/ui/icons";

export function PlanWaitingCard({ exploring }: { exploring: boolean }) {
  return (
    <Card className="@container">
      <CardHeader>
        <CardTitle className="flex-[1_1_12rem]">What changes behind the scenes</CardTitle>
      </CardHeader>
      <CardBody>
        <p aria-live="polite" className="max-w-[62ch] text-pretty">
          {exploring ? (
            <span className="inline-flex items-center gap-2">
              <AgentMark agent="LOGIQ" size="sm" />
              LOGIQ is linking your words to the models
              <LoaderCircle
                aria-hidden="true"
                className="text-ink-muted size-3.5 motion-safe:animate-spin"
              />
            </span>
          ) : (
            "No line item in the connected models was chosen for this request."
          )}
        </p>
      </CardBody>
    </Card>
  );
}
