// A Conversation entry's questions, behind Show more: each label and text, then who it's with in
// plain words ("asks you; needs Finance", ADR 0010 §6, ADR 0014).
import { ShowMore } from "@/ui/show-more";
import { askedLine } from "../question-words";
import type { Cr, Question } from "../schemas";

export function EntryQuestions({
  questions,
  me,
  owner,
}: {
  questions: Question[];
  me: string | null;
  owner: Cr["owner"] | undefined;
}) {
  if (questions.length === 0) return null;
  return (
    <ShowMore
      label={`Show the ${String(questions.length)} ${questions.length === 1 ? "question" : "questions"}`}
    >
      <ul className="grid gap-2">
        {questions.map((q) => (
          <li key={q.id} className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-2">
            <span className="text-mono font-mono font-medium">{q.label}</span>
            <span>
              {q.text} <span className="text-meta text-ink-muted">· {askedLine(q, me, owner)}</span>
            </span>
          </li>
        ))}
      </ul>
    </ShowMore>
  );
}
