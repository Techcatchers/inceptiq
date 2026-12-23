"use client";

// A decision tag that opens its decision (DESIGN.md, The rule): the label in mono on surface-muted,
// radius sm, a dotted border-strong underline (solid on hover and while open), at least 1.5rem high
// (1.75rem under 40rem). It opens `ui/popover`'s small card (Floating; a sheet below 55rem) with the
// question, the answer, and who answered and when; Close takes focus, and Esc, Close or a click
// outside returns it to the tag. `AssumedTag` is the same for a param nobody decided: dashed,
// ink-muted, `CircleDashed`, never a status colour. A label that isn't a decision ("the request")
// reads as text.
import type { ReactNode } from "react";
import { cn } from "./cn";
import { CircleDashed } from "./icons";
import { Popover } from "./popover";

const LABEL = /^D\d+[a-z]?$/;

const TAG =
  "text-tag inline-flex min-h-6 items-center gap-1 rounded-sm px-1.5 font-medium max-sm:min-h-7";

export interface DecisionNote {
  /** The question LOGIQ asked, as asked. */
  question: string | null;
  /** The decision in force, in the answerer's words. */
  answer: string;
  /** "Answered by Sofia Lindqvist · 2 days ago · Open in Conversation". */
  meta: ReactNode;
}

export function DecisionTag({ label, note }: { label: string; note: DecisionNote | null }) {
  if (!LABEL.test(label)) return <span className="text-meta text-ink-muted">{label}</span>;
  if (!note)
    return (
      <span translate="no" className={cn(TAG, "bg-surface-muted font-mono")}>
        {label}
      </span>
    );
  return (
    <Popover
      label={`${label}: ${note.answer}`}
      title={label}
      placement="bottom start"
      trigger={<span translate="no">{label}</span>}
      triggerClass={cn(
        TAG,
        "bg-surface-muted text-ink cursor-pointer font-mono underline decoration-border-strong decoration-dotted underline-offset-[0.2em]",
        "data-[hovered=true]:bg-hairline data-[hovered=true]:decoration-solid aria-expanded:bg-hairline aria-expanded:decoration-solid",
      )}
    >
      {note.question && <p className="text-meta text-ink-muted max-w-[56ch]">{note.question}</p>}
      <p className="max-w-[56ch]">{note.answer}</p>
      <p className="text-meta text-ink-muted">{note.meta}</p>
    </Popover>
  );
}

export function AssumedTag({
  what,
  value,
  param,
  scenarios,
}: {
  /** What was assumed, in words ("which countries"). */
  what: string;
  /** The value the runs used, in words. */
  value: string;
  /** The frame param's name, in mono. */
  param: string;
  /** The scenarios that exercise it ("S3, S6"). */
  scenarios: string[];
}) {
  return (
    <Popover
      label={`Assumed: ${what}`}
      title="Assumed, not decided"
      placement="bottom start"
      trigger={
        <>
          <CircleDashed aria-hidden="true" className="size-3 shrink-0" />
          Assumed: {what}
        </>
      }
      triggerClass={cn(
        TAG,
        "border-border-strong text-ink-muted cursor-pointer border border-dashed bg-transparent",
        "data-[hovered=true]:bg-surface-muted data-[hovered=true]:text-ink aria-expanded:bg-surface-muted aria-expanded:text-ink",
      )}
    >
      <p className="max-w-[56ch]">{value}</p>
      <p className="max-w-[56ch]">Nobody has decided it. PROTOLAB used this value to run.</p>
      <p className="text-meta text-ink-muted">
        <code translate="no" className="font-mono">
          {param}
        </code>
        {scenarios.length > 0 && <> · exercised by {scenarios.join(", ")}</>}
      </p>
    </Popover>
  );
}
