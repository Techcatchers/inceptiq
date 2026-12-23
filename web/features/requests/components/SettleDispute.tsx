"use client";

// "Settle this" on the owner's waiting card: the people with the authority answered a question
// differently (ADR 0004 §5), so it shows each answer with who gave it, and the requirement owner picks
// one (resolve_question). The current answers come from the question as Conversation reads it.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { Button } from "@/ui/button";
import { OptionGroup, OptionRow } from "@/ui/option-group";
import { ShowMore } from "@/ui/show-more";
import type { AnswerBody } from "../api";
import { useResolve } from "../hooks";
import type { Question } from "../schemas";

/** Each distinct answer, as a choice: an option's text, or someone's own words. */
function choices(question: Question): { id: string; text: string; body: AnswerBody; by: string }[] {
  const seen = new Map<string, { id: string; text: string; body: AnswerBody; by: string[] }>();
  for (const a of question.answers) {
    const id = a.option_id ?? `other:${a.other_text ?? ""}`;
    const text = a.option_id
      ? (question.options.find((o) => o.id === a.option_id)?.text ?? a.option_id)
      : (a.other_text ?? "");
    const body: AnswerBody = a.option_id ? { option_id: a.option_id } : { other_text: text };
    const entry = seen.get(id) ?? { id, text, body, by: [] };
    entry.by.push(`${a.person.display_name} · ${formatClock(a.at)}`);
    seen.set(id, entry);
  }
  return [...seen.values()].map((c) => ({ ...c, by: c.by.join(", ") }));
}

export function SettleDispute({ question, crId }: { question: Question; crId: string }) {
  const [choice, setChoice] = useState<string | null>(null);
  const resolve = useResolve(question.id, crId);
  const list = choices(question);
  const picked = list.find((c) => c.id === choice);
  return (
    <ShowMore
      label={
        <>
          Settle this <span className="sr-only">({question.label})</span>
        </>
      }
    >
      <div className="grid gap-3">
        <p className="max-w-[62ch]">
          {question.department
            ? `The people who sign off for ${question.department.name}`
            : "The people asked"}{" "}
          answered differently. Pick the answer that stands; it becomes the decision.
        </p>
        <OptionGroup
          label={`Settle ${question.label}: ${question.text}`}
          value={choice}
          onChange={setChoice}
        >
          {list.map((c) => (
            <OptionRow key={c.id} value={c.id} title={c.text} detail={c.by} />
          ))}
        </OptionGroup>
        {resolve.isError && (
          <p role="alert" className="text-danger">
            Not settled: {messageOf(resolve.error)}
          </p>
        )}
        <Button
          variant="secondary"
          className="w-fit"
          isDisabled={!picked}
          isPending={resolve.isPending}
          onPress={() => {
            if (picked) resolve.mutate(picked.body);
          }}
        >
          Settle with this answer
        </Button>
      </div>
    </ShowMore>
  );
}
