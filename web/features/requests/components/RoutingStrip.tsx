// The question card's routing note (ADR 0010 §6): one neutral strip, surface and hairline with an
// ink-muted icon, never a status or accent colour. Its actions are described by its first line, so a
// screen reader's list of buttons ("Ask Priya") keeps the sentence they answer. On the phone they
// stretch to touch height.
import { useId, type ReactNode } from "react";
import { Avatar } from "@/ui/avatar";
import { cn } from "@/ui/cn";
import { Building2, CircleDashed, Clock, Split } from "@/ui/icons";
import type { StripIcon } from "../question-words";

const ICONS = { building: Building2, dashed: CircleDashed, clock: Clock, split: Split };

export function RoutingStrip({
  icon,
  title,
  meta,
  actions,
  phone,
}: {
  icon: StripIcon;
  title: ReactNode;
  meta: ReactNode;
  /** Given the first line's id, for `aria-describedby`. */
  actions?: (describedBy: string) => ReactNode;
  phone?: boolean;
}) {
  const id = useId();
  const Glyph = typeof icon === "string" ? ICONS[icon] : null;
  const person = typeof icon === "string" ? "" : icon.person;
  return (
    <div className="bg-surface border-hairline flex flex-wrap items-center gap-x-4 gap-y-3 rounded-md border px-4 py-3">
      <div className="flex min-w-0 flex-1 basis-80 items-start gap-3">
        <span className="text-ink-muted mt-0.5 shrink-0 [&_svg]:size-4">
          {Glyph ? <Glyph aria-hidden="true" /> : <Avatar name={person} size="sm" />}
        </span>
        <div className="grid gap-0.5">
          <p id={id} className="font-medium">
            {title}
          </p>
          <div className="text-meta text-ink-muted">{meta}</div>
        </div>
      </div>
      {actions && (
        <div className={cn("flex flex-wrap gap-2", phone && "[&>*]:h-touch grid w-full")}>
          {actions(id)}
        </div>
      )}
    </div>
  );
}
