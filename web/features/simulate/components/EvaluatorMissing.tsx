// The evaluator's scores section when its scoring didn't come back:
// what shows below instead, and that nothing is decided where the runs differ.
import { Card, CardBody } from "@/ui/card";
import { CircleDashed } from "@/ui/icons";

export function EvaluatorMissing() {
  return (
    <Card>
      <CardBody className="pt-card-y">
        <p className="flex items-start gap-2">
          <CircleDashed aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span>
            <strong className="font-semibold">
              The evaluator&apos;s scoring didn&apos;t come back.
            </strong>{" "}
            Below are each run&apos;s code checks and its own work, not scored. Where the runs&apos;
            figures differ, nothing is decided until you answer.
          </span>
        </p>
      </CardBody>
    </Card>
  );
}
