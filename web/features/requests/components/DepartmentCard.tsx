"use client";

// For someone in a department who isn't asked (ADR 0014 §3):
// what the department is asked, read only, and who it waits on: "Finance is asked D1 and D3 ·
// waiting for Priya Shah or Tomás Ferreira to answer or assign it". They're told if it's assigned
// to them.
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Clock } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { signersOf, useDirectory } from "../directory";
import { crHref } from "../helpers";
import { andList } from "../question-words";
import type { Card as ForYouCard } from "../schemas";

type Props = { card: Extract<ForYouCard, { kind: "department" }>; crId: string; focus: boolean };

export function DepartmentCard({ card, crId, focus }: Props) {
  const directory = useDirectory(crId).data;
  const dept = card.department.name;
  const labels = card.question_labels;
  const them = labels.length > 1 ? "them" : "it";
  const signers = signersOf(directory, card).map((p) => p.display_name);
  const who =
    signers.length > 1
      ? `${signers.slice(0, -1).join(", ")} or ${signers.at(-1) ?? ""}`
      : (signers[0] ?? `${dept}'s sign-off people`);
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>
          {dept} is asked {andList(labels)}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="flex max-w-[62ch] items-start gap-2">
          <Clock aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          {card.assignee
            ? `Waiting for ${card.assignee.display_name}, who answers ${them} for ${dept}.`
            : `Waiting for ${who} to answer or assign ${them}. You're told if it's assigned to you.`}
        </p>
        <p className="text-meta text-ink-muted max-w-[62ch]">
          You&apos;re in {dept}, so you can see {them}; only a sign-off person, or whoever they
          assign, answers.
        </p>
      </CardBody>
      <CardFooter>
        <TextLink href={crHref(crId, "conversation")}>
          See the questions in the Conversation
        </TextLink>
      </CardFooter>
    </Card>
  );
}
