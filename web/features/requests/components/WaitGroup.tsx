"use client";

// One person (or the people a department's question went to) the request waits on (ADR 0010 §6): "Waiting
// on Priya Shah (Finance) · 2 questions · asked 3 hours ago", a reminder, then each question's text with its
// label trailing. A question
// with someone else opens beside the card (`onOpen`), where the owner can answer it themselves.
import { formatExact, formatRelative } from "@/lib/dates";
import { Avatar } from "@/ui/avatar";
import { TextButton } from "@/ui/button";
import type { WaitGroup as Group } from "../question-words";
import { andList } from "../question-words";
import { RemindButton } from "./RemindButton";
import { questionAnchor } from "../stage";
import { DOT } from "../helpers";

/** Who Remind names: the department when several of its people were asked, else the person. */
function remindName(group: Group): string {
  const [first] = group.people;
  if (group.people.length > 1 && group.department) return group.department.name;
  return first?.display_name ?? "";
}

type Props = {
  group: Group;
  /** The person is the requester looking at it. */
  you: boolean;
  /** The question open beside the card, if any. */
  opened: string | null;
  onOpen: (questionId: string) => void;
  /** The questions that can open here (those Conversation holds). */
  openable: { has: (questionId: string) => boolean };
  /** `send` reminds every question given; null while archived (no one is reminded). */
  remind: { pending: boolean; send: (questionIds: string[]) => void } | null;
};

export function WaitGroup({ group, you, opened, onOpen, openable, remind }: Props) {
  const count = group.questions.length;
  const [first] = group.people;
  const who = andList(group.people.map((p) => p.display_name));
  // Several people: a department was asked; the reminder goes to all of them.
  const remindWho = remindName(group);
  return (
    <section className="border-hairline grid gap-2 border-b py-3 first:pt-0 last:border-b-0">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        <Avatar name={first?.display_name ?? who} />
        <p className="text-ink-muted min-w-0 flex-1 basis-56 pt-1">
          Waiting on <span className="text-ink font-semibold">{you ? "you" : who}</span>
          {!you && group.department && ` (${group.department.name})`}
          {/* No-break spaces: the · never starts or ends a line (DESIGN.md, principle 7). The
              time is relative ("asked 6 days ago"), exact on hover. */}
          {DOT}
          {count} {count === 1 ? "question" : "questions"}
          {group.since && (
            <>
              {DOT}asked{" "}
              <time
                dateTime={group.since}
                title={formatExact(group.since)}
                className="whitespace-nowrap"
              >
                {formatRelative(group.since)}
              </time>
            </>
          )}
        </p>
        {!you && remind && (
          <RemindButton
            name={remindWho}
            pending={remind.pending}
            onPress={() => {
              remind.send(group.questions.map((q) => q.question_id));
            }}
          />
        )}
      </div>
      <ul className="grid gap-1 pl-10">
        {group.questions.map((q) => (
          <li
            key={q.question_id}
            // The stage's See the question lands here, unless the question is open beside the card.
            id={opened === q.question_id ? undefined : questionAnchor(q.question_id)}
            tabIndex={-1}
            className="focus-visible:outline-accent max-w-[62ch] outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            {you || !openable.has(q.question_id) ? (
              q.text
            ) : (
              <TextButton
                aria-expanded={opened === q.question_id}
                aria-controls={opened === q.question_id ? `open-${q.question_id}` : undefined}
                className="text-ink data-[hovered=true]:text-ink h-auto text-left font-normal whitespace-normal data-[hovered=true]:underline"
                onPress={() => {
                  onOpen(q.question_id);
                }}
              >
                {q.text}
              </TextButton>
            )}
            <span className="text-mono text-ink-muted font-mono">
              {DOT}
              {q.label}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
