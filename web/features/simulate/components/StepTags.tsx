"use client";

// A rule step's tags: a decision tag per decision it rests on, opening the
// question and the answer in force (with a link to where it's recorded), then an "Assumed: …" tag per
// param it names that nobody decided.
import { When } from "@/features/requests/components/When";
import { AssumedTag, DecisionTag } from "@/ui/decision-tag";
import type { RuleLine } from "@/ui/flow-rule";
import { TextLink } from "@/ui/link";
import { exercising, isAssumed, paramWords, valueWords } from "../flow-view";
import type { DecisionData } from "../useDecisionNotes";

export interface StepTagContext {
  /** Where a decision's popover links: the CR's Conversation, or the contract's Decisions. */
  open: { href: string; label: string };
  notes: Map<string, DecisionData>;
  params: { name: string; value: unknown; source: Record<string, unknown> }[];
  scenarios: { id: string; exercises?: string[] }[];
}

export function StepTags({ line, context }: { line: RuleLine; context: StepTagContext }) {
  const { open, notes, params, scenarios } = context;
  const assumed = params.filter((p) => isAssumed(p) && line.params?.includes(p.name));
  return (
    <>
      {(line.decisions ?? []).map((label) => {
        const d = notes.get(label);
        return (
          <DecisionTag
            key={label}
            label={label}
            note={
              d
                ? {
                    question: d.question,
                    answer: d.answer,
                    meta: (
                      <>
                        {d.by ? `Answered by ${d.by}` : "Answered"} · <When at={d.at} /> ·{" "}
                        <TextLink href={open.href}>{open.label}</TextLink>
                      </>
                    ),
                  }
                : null
            }
          />
        );
      })}
      {assumed.map((p) => (
        <AssumedTag
          key={p.name}
          what={paramWords(p.name)}
          value={valueWords(p.value)}
          param={p.name}
          scenarios={exercising(scenarios, p.name)}
        />
      ))}
    </>
  );
}
