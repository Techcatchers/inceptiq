// Text with code in it (database-helpers' `Words`): a host, a user or a statement in mono, never
// translated; the rest as plain text.
import type { Words as Parts } from "../database-helpers";

export function Words({ words }: { words: Parts }) {
  return words.map((part, i) =>
    typeof part === "string" ? (
      part
    ) : (
      // The parts never reorder: their place is their identity.
      <code key={i} translate="no" className="[overflow-wrap:anywhere]">
        {part.code}
      </code>
    ),
  );
}
