// One row of the drafting card's progress: done (CircleCheck, in success) or not yet (CircleDashed),
// with a meta note on the right. The icon is decorative; the words carry the state.
import type { ReactNode } from "react";
import { CircleCheck, CircleDashed } from "@/ui/icons";

export function ProgressStep({
  done,
  note,
  children,
}: {
  done: boolean;
  note?: string;
  children: ReactNode;
}) {
  const Icon = done ? CircleCheck : CircleDashed;
  return (
    <li className="flex items-baseline gap-2 py-2">
      <Icon
        aria-hidden="true"
        className={`size-4 shrink-0 self-center ${done ? "text-success" : "text-ink-muted"}`}
      />
      <span className="min-w-0 flex-1">{children}</span>
      {note && <span className="text-meta text-ink-muted">{note}</span>}
    </li>
  );
}
