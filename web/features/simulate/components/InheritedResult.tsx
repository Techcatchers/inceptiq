// An inherited case's result (the change-this design): an icon plus words, never colour
// alone. The same is quiet (ink-muted); a change explained by this request is ink at 500, with what
// explains it (decision tags, or the params by name); a change nothing explains is the one amber mark
// on the screen. `compact` (the Contract page's table) drops the second line and "explained".
import { Check, CircleDashed, PenLine, TriangleAlert } from "@/ui/icons";
import type { Inherited } from "../inherited";
import { ExplainedBy } from "./ExplainedBy";

const ICON = "mt-0.5 size-3.5 shrink-0";

export function InheritedResult({
  inherited,
  compact = false,
}: {
  inherited: Pick<Inherited, "result" | "explained_by">;
  compact?: boolean;
}) {
  const { result, explained_by: by } = inherited;
  if (result === "same")
    return (
      <span className="text-meta text-ink-muted inline-flex items-start gap-1.5">
        <Check aria-hidden="true" className={ICON} />
        The same
      </span>
    );
  if (result === null)
    return (
      <span className="grid gap-0.5">
        <span className="text-meta text-ink-muted inline-flex items-start gap-1.5">
          <CircleDashed aria-hidden="true" className={ICON} />
          Not compared
        </span>
        {!compact && (
          <span className="text-meta text-ink-muted">The runs gave no figure for it.</span>
        )}
      </span>
    );
  if (by.length === 0)
    return (
      <span className="grid gap-0.5">
        <span className="text-meta text-warning inline-flex items-start gap-1.5 font-medium">
          <TriangleAlert aria-hidden="true" className={ICON} />
          Changed · not explained by this request&apos;s decisions
        </span>
        {!compact && (
          <span className="text-meta text-ink-muted">
            Check it: no decision or value of this request explains the change.
          </span>
        )}
      </span>
    );
  return (
    <span className="grid gap-0.5">
      <span className="text-meta text-ink inline-flex flex-wrap items-start gap-1.5 font-medium">
        <PenLine aria-hidden="true" className={ICON} />
        {compact ? (
          <>
            Changed · <ExplainedBy names={by} />
          </>
        ) : (
          "Changed · explained"
        )}
      </span>
      {!compact && (
        <span className="text-meta text-ink-muted">
          by <ExplainedBy names={by} />
        </span>
      )}
    </span>
  );
}
