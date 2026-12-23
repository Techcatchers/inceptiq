"use client";

// The requirement owner's view (approved screen 5; ADR 0010 §6): what the request waits on, grouped by
// who it waits on, oldest first, each with a manual reminder; then the approvals departments are asked
// for, and any dispute to settle. A question asked of someone else opens beside the card, where the
// owner can answer it themselves (stated, ADR 0010 §3).
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { StatusLabel } from "@/ui/status-label";
import { crHref } from "../helpers";
import { useConversation, useRemind } from "../hooks";
import { groupWaiting } from "../question-words";
import type { Cr, Card as ForYouCard, Question } from "../schemas";
import { QuestionCard } from "./QuestionCard";
import { SettleDispute } from "./SettleDispute";
import { WaitApprovals } from "./WaitApprovals";
import { WaitGroup } from "./WaitGroup";

type Props = {
  card: Extract<ForYouCard, { kind: "waiting" }>;
  crId: string;
  focus: boolean;
  owner: Cr["owner"] | undefined;
  onSay: (said: string) => void;
  /** Archived: questions are paused, and no one is reminded. */
  archived?: boolean;
};

/** "Waiting on 2 people", "Waiting on you", or "Waiting on you and 1 other". */
function titleOf(people: Set<string>, owner: string | undefined): string {
  const you = Boolean(owner && people.has(owner));
  const n = people.size - (you ? 1 : 0);
  if (!you) return `Waiting on ${String(n)} ${n === 1 ? "person" : "people"}`;
  return n === 0
    ? "Waiting on you"
    : `Waiting on you and ${String(n)} ${n === 1 ? "other" : "others"}`;
}

export function WaitingCard({ card, crId, focus, owner, onSay, archived }: Props) {
  const remind = useRemind(crId);
  const [opened, setOpened] = useState<string | null>(null);
  // The questions themselves, with their answers: the waiting card's own entries carry neither.
  const byId = new Map<string, Question>();
  for (const q of useConversation(crId).data?.flatMap((e) => e.questions) ?? []) byId.set(q.id, q);
  const { groups, approvals } = groupWaiting(card.open);
  const people = new Set([
    ...groups.flatMap((g) => g.people.map((p) => p.id)),
    ...approvals.flatMap((a) => a.asked.map((p) => p.id)),
  ]);
  const sender = { pending: remind.isPending, send: remind.mutate };
  const open = opened ? byId.get(opened) : undefined;
  const disputed = card.open.flatMap((q) => {
    const question = byId.get(q.question_id);
    return question?.status === "disputed" ? [question] : [];
  });
  return (
    <>
      <Card variant={focus ? "focus" : "default"}>
        <CardHeader>
          <CardTitle>{titleOf(people, owner?.id)}</CardTitle>
          <StatusLabel tone="waiting" className="text-meta ml-auto">
            {card.answered} of {card.total} answered
          </StatusLabel>
        </CardHeader>
        <CardBody className="gap-0">
          {groups.map((g) => (
            <WaitGroup
              key={g.key}
              group={g}
              you={g.key === owner?.id}
              opened={opened}
              onOpen={(id) => {
                setOpened(opened === id ? null : id);
              }}
              openable={byId}
              remind={archived ? null : sender}
            />
          ))}
          <WaitApprovals approvals={approvals} remind={sender} />
          {disputed.map((question) => (
            <SettleDispute key={question.id} question={question} crId={crId} />
          ))}
          {remind.isError && (
            <p role="alert" className="text-danger">
              The reminder wasn&apos;t sent: {messageOf(remind.error)}
            </p>
          )}
          {remind.isSuccess && (
            <p role="status">
              <StatusLabel tone="ok">Reminder sent</StatusLabel>
            </p>
          )}
        </CardBody>
        <CardFooter>
          <TextLink href={crHref(crId, "conversation")}>See the questions</TextLink>
        </CardFooter>
      </Card>
      {open && (
        <div id={`open-${open.id}`}>
          <QuestionCard
            question={open}
            crId={crId}
            owner={owner}
            onAsked={onSay}
            onSaved={() => {
              setOpened(null);
            }}
          />
        </div>
      )}
    </>
  );
}
