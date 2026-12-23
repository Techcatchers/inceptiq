// Under Home's composer: what a mention does, or, while nothing can be sent (no system connected),
// why and what to do, in ink, as the disabled box's description (`id`).
import type { ReactNode } from "react";

export function ComposerHint({ id, blocked }: { id: string; blocked: ReactNode }) {
  if (blocked !== null)
    return (
      <p id={id} className="text-meta text-ink">
        {blocked}
      </p>
    );
  return (
    <p className="text-meta text-ink-muted">
      A department you mention gets its rule questions straight away; a person you mention gets
      their department&apos;s rule questions and signs the request. Typing @ opens the list.
    </p>
  );
}
