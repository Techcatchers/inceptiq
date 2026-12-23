// A system's Today or After lines in body text, each with its decision tags, or a quiet line when
// there are none. Lines are model-written text: shown as text. Shared by the system row (k = 3) and
// the system card (two runs).
import { DecisionTags } from "@/features/contract/components/DecisionTags";
import type { Line } from "../schemas";

export function SystemLines({ items, empty }: { items: Line[] | undefined; empty: string }) {
  if (!items?.length) return <span className="text-ink-muted">{empty}</span>;
  return items.map((l, i) => (
    // Lines are in the API's order and may repeat text.
    <span key={i} className="block">
      {l.text} {l.decisions?.length ? <DecisionTags labels={l.decisions} /> : null}
    </span>
  ));
}
