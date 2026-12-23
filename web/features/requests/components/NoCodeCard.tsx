// Impact with no code connection: one muted card. The impact isn't mapped, and
// the code's risk factors stay unmeasured rather than failed (ADR 0007).
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";

export function NoCodeCard() {
  return (
    <Card variant="muted">
      <CardHeader>
        <CardTitle>No code system is connected</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          So the impact isn&apos;t mapped. The code&apos;s risk factors stay unmeasured, not failed,
          so the risk level isn&apos;t raised for it.
        </p>
        <p>
          <TextLink href="/integrations/">Connect a code system in Integrations</TextLink>
        </p>
      </CardBody>
    </Card>
  );
}
