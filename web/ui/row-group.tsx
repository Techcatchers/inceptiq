// One group of rows inside a RowList (the request-rows design: Requests' Needs you and In
// progress): a surface band ruled above and below with its heading and the whole group's count
// ("Needs you, 2" to screen readers), then the group's rows. The first band drops its top rule: the
// card header's rule is already there. Pass `RowListItem`s.
import { useId, type ReactNode } from "react";
import { cn } from "./cn";

export function RowGroup({
  title,
  count,
  first,
  children,
}: {
  title: string;
  /** The whole group's size, even while only some of its rows show. */
  count: number;
  /** The list's first group: no rule above its band. */
  first?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id}>
      <div
        className={cn("bg-surface border-hairline px-card-x border-y py-2", first && "border-t-0")}
      >
        {/* Named "Needs you, 2": an sr-only comma would be read as its own word. */}
        <h3
          id={id}
          aria-label={`${title}, ${String(count)}`}
          className="text-meta text-ink font-semibold"
        >
          {title}
          <span className="text-ink-muted ml-1.5 font-normal tabular-nums">{count}</span>
        </h3>
      </div>
      <ul className="divide-hairline divide-y">{children}</ul>
    </div>
  );
}
