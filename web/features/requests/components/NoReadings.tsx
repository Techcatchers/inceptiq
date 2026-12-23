// Simulate before every blocking decision is in (the design's "No readings yet"): PROTOLAB doesn't
// simulate a guess. It says how many decisions are in, and points to who has the open ones.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import type { Cr } from "../schemas";

export function NoReadings({ cr }: { cr: Cr }) {
  const { questions, answered } = cr.counts;
  return (
    <Card variant="muted">
      <CardHeader>
        <CardTitle>No readings yet</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          PROTOLAB doesn&apos;t simulate a guess. {answered} of {questions} decisions are in; the
          readings run once every blocking one is answered.
        </p>
        <p>
          <TextLink href={crHref(cr.id, "foryou")}>See what it waits on</TextLink>
        </p>
      </CardBody>
    </Card>
  );
}
