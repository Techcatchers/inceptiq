// A department question's options for someone in it who can't answer (ADR 0014 §3):
// plain surface rows under "The options LOGIQ gave Finance", with no radios
// and never a disabled control, since there's nothing for them to choose.
import type { Question } from "../schemas";

export function ReadOnlyOptions({ question }: { question: Question }) {
  const dept = question.department?.name ?? "its department";
  return (
    <section aria-labelledby={`${question.id}-options`} className="grid gap-2">
      <h3 id={`${question.id}-options`} className="text-meta text-ink-muted font-medium">
        The options LOGIQ gave {dept}
      </h3>
      <ul className="grid gap-2">
        {question.options.map((o) => (
          <li
            key={o.id}
            className="bg-surface border-hairline text-ink grid gap-0.5 rounded-md border px-4 py-3"
          >
            {o.text}
            {o.detail && <span className="text-body text-ink-muted">{o.detail}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
