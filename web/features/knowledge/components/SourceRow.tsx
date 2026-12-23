// The Sources row (DESIGN.md, Knowledge base): one fixed track list, `1.25rem minmax(0,1fr) 6.5rem
// 11.5rem`, so every row's entries and status start at the same x: the icon, the name (500) with its
// suffix in meta, the entry count right-aligned, the status as icon plus words. Line 2 is the version
// and its age; an optional line 3 says what's wrong in the stored reason's fixed words. The whole row
// is the link. Under a 40rem card the two right columns fold under the name, status first.
import type { ReactNode } from "react";
import { cn } from "@/ui/cn";
import type { LucideIcon } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { RowListItem } from "@/ui/row-list";
import { StatusLabel } from "@/ui/status-label";
import type { Status } from "../health";

export function SourceRow({
  icon: Icon,
  name,
  mono,
  suffix,
  entries,
  status,
  line,
  problem,
  href,
}: {
  icon: LucideIcon;
  name: string;
  mono?: boolean;
  suffix?: string;
  entries: string;
  status: Status;
  line?: ReactNode;
  problem?: ReactNode;
  /** The row's link; without one the row is still. */
  href?: string;
}) {
  const title = (
    <span translate={mono ? "no" : undefined} className={cn("font-medium", mono && "font-mono")}>
      {name}
    </span>
  );
  return (
    <RowListItem still={!href} className="@container">
      <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_6.5rem] gap-x-3 gap-y-1 @min-[40rem]:grid-cols-[1.25rem_minmax(0,1fr)_6.5rem_11.5rem]">
        <Icon aria-hidden="true" className="text-ink-muted row-start-1 mt-0.5 size-4" />
        <p className="col-span-2 row-start-1 min-w-0 break-words @min-[40rem]:col-span-1">
          {href ? (
            <TextLink href={href} stretched className="text-ink hover:text-ink no-underline">
              {title}
            </TextLink>
          ) : (
            title
          )}
          {suffix && <span className="text-meta text-ink-muted"> · {suffix}</span>}
        </p>
        <span className="text-meta text-ink-muted col-start-3 row-start-2 text-right tabular-nums @min-[40rem]:row-start-1">
          {entries}
        </span>
        <span className="col-start-2 row-start-2 @min-[40rem]:col-start-4 @min-[40rem]:row-start-1 @min-[40rem]:justify-self-end">
          <StatusLabel
            tone={status.tone}
            className={cn("text-meta font-medium", status.quiet && "text-ink-muted font-normal")}
          >
            {status.label}
          </StatusLabel>
        </span>
        {line && (
          <div className="text-meta text-ink-muted col-[2/-1] row-start-3 min-w-0 @min-[40rem]:row-start-2">
            {line}
          </div>
        )}
        {problem && (
          <div className="col-[2/-1] row-start-4 min-w-0 @min-[40rem]:row-start-3">{problem}</div>
        )}
      </div>
    </RowListItem>
  );
}
