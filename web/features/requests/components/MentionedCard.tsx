"use client";

// The requester mentioned the caller, or their department, in a reply that asked them nothing (ADR
// 0010 §2, ADR 0014 §5): who, which department (or "you"), the reply in full, and what it means: a
// department is told and Consulted; a person mentioned signs the request themselves. The API sends the
// latest mention, after anything that waits on them.
import { formatWhen } from "@/lib/dates";
import { Avatar } from "@/ui/avatar";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { crHref, firstName } from "../helpers";
import type { Card as ForYouCard } from "../schemas";

type Props = { card: Extract<ForYouCard, { kind: "mentioned" }>; crId: string; focus: boolean };

export function MentionedCard({ card, crId, focus }: Props) {
  const by = firstName(card.by.display_name);
  const whom = card.department?.name ?? "you";
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader className="flex-nowrap items-start">
        <span className="flex items-start gap-3">
          <Avatar name={card.by.display_name} />
          <CardTitle className="pt-0.5">
            {by} mentioned {whom} on {crId}
          </CardTitle>
        </span>
        <time
          dateTime={card.at}
          className="text-meta text-ink-muted ml-auto shrink-0 pt-1.5 tabular-nums"
        >
          {formatWhen(card.at)}
        </time>
      </CardHeader>
      <CardBody>
        <blockquote className="bg-surface-muted max-w-[72ch] rounded-md px-4 py-3 [overflow-wrap:anywhere] whitespace-pre-line">
          {card.text}
        </blockquote>
        <p className="text-meta text-ink-muted max-w-[62ch]">
          {card.department
            ? `You're in ${card.department.name}. Nothing is asked of you; you're Consulted on this request, and a reply in the Conversation reaches ${by}.`
            : `A person mentioned signs ${crId} themselves, so you sign it at sign-off. Nothing else is asked of you now; a reply in the Conversation reaches ${by}.`}
        </p>
      </CardBody>
      <CardFooter>
        <TextLink href={crHref(crId, "conversation")}>Reply in the Conversation</TextLink>
      </CardFooter>
    </Card>
  );
}
