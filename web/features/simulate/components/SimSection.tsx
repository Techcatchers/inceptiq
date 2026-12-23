// A section of Simulate's two-run views: a `section` labelled by its h3
// at title size, an optional count in ink-subtle, an optional meta at the right, one purpose line,
// then its cards. Its heading takes focus after a jump from the section bar (tabindex -1), and sits
// clear of the sticky bar (`scroll-mt`). More space above a heading than below it.
import type { ReactNode } from "react";
import { cn } from "@/ui/cn";

/** Clear of the sticky section bar (4.75rem), and of the run filter under it on Evaluation under
 * 55rem (7.75rem). */
const scrollClear = (deep = false) =>
  deep ? "scroll-mt-19 max-tablet:scroll-mt-31" : "scroll-mt-19";

export function SimSection({
  id,
  title,
  count,
  meta,
  purpose,
  children,
  className,
  deep,
}: {
  /** The section's anchor (`s-systems`): its heading's id, which the section bar links to. */
  id: string;
  title: string;
  count?: number;
  meta?: ReactNode;
  purpose: ReactNode;
  children: ReactNode;
  className?: string;
  /** On Evaluation, where the run filter sticks under the bar on narrow screens. */
  deep?: boolean;
}) {
  return (
    <section aria-labelledby={id} className={cn("grid min-w-0 gap-3 pt-4", className)}>
      <div className="grid gap-1">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h3
            id={id}
            tabIndex={-1}
            data-section
            className={cn(
              "text-title focus-visible:outline-accent rounded-sm font-semibold outline-none focus-visible:outline-2 focus-visible:outline-offset-2",
              scrollClear(deep),
            )}
          >
            {title}
            {count !== undefined && (
              <span className="text-ink-subtle ml-2 font-semibold tabular-nums">{count}</span>
            )}
          </h3>
          {meta && <span className="text-meta text-ink-muted ml-auto">{meta}</span>}
        </div>
        <p className="text-ink-muted max-w-[72ch]">{purpose}</p>
      </div>
      {children}
    </section>
  );
}
