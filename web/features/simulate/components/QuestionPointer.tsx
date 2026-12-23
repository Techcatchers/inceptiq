"use client";

// LOGIQ asked (the disagreement state): the runs read an undecided rule differently, so LOGIQ asked
// the guess check's question. Each label with its question when For you carries it, that Approve
// waits for the answer, and a link to answer it on For you.
import { ButtonLink } from "@/ui/button";
import { AgentMark } from "@/ui/agent-mark";
import { crHref } from "@/features/requests/helpers";
import { useForYou } from "@/features/requests/hooks";
import type { ForYou } from "@/features/requests/schemas";
import { DecisionTags } from "@/features/contract/components/DecisionTags";

/** The question's text for a label, from For you's question and waiting cards. */
function questionText(forYou: ForYou | undefined, label: string): string | undefined {
  for (const card of forYou?.cards ?? []) {
    if (card.kind === "question" && card.question.label === label) return card.question.text;
    if (card.kind === "waiting") {
      const open = card.open.find((q) => q.label === label);
      if (open) return open.text;
    }
  }
  return undefined;
}

export function QuestionPointer({ id, asked }: { id: string; asked: string[] }) {
  const forYou = useForYou(id);
  const first = asked[0] ?? "";
  return (
    <div className="bg-surface border-hairline flex flex-wrap items-start gap-3 rounded-md border px-3 py-2">
      <AgentMark agent="LOGIQ" size="sm" />
      <div className="grid min-w-0 flex-1 gap-1">
        <p className="font-semibold">
          LOGIQ asked {asked.length === 1 ? "a question" : `${String(asked.length)} questions`}.
        </p>
        <ul className="grid gap-1">
          {asked.map((label) => (
            <li key={label}>
              <DecisionTags labels={[label]} /> {questionText(forYou.data, label)}
            </li>
          ))}
        </ul>
        <p className="text-meta text-ink-muted">
          Nobody decided it, and the runs read it differently. Approve waits for the answer.
        </p>
      </div>
      <ButtonLink variant="secondary" href={crHref(id, "foryou")}>
        Answer {first}
      </ButtonLink>
    </div>
  );
}
