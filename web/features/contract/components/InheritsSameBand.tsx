"use client";

// The scenarios a signed version asserted that stay the same here, collapsed to one surface band:
// "and 5 the same · I-01, I-02, I-04 · Show them", opening them
// in place above it.
import { TextButton } from "@/ui/button";

export function InheritsSameBand({
  hidden,
  more,
  open,
  onToggle,
}: {
  /** The IDs not shown yet. */
  hidden: string[];
  /** Some of the same already show above ("and 5 more the same"). */
  more: boolean;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <tr className="bg-surface border-hairline border-y max-sm:group-data-stack/table:block">
      <td colSpan={4} className="text-meta px-3 py-2 max-sm:group-data-stack/table:block">
        {!open && (
          <>
            <strong className="font-semibold">
              and {hidden.length} {more ? "more " : ""}the same
            </strong>
            <span className="text-ink-muted">
              {" "}
              · <span translate="no">{hidden.join(", ")}</span> ·{" "}
            </span>
          </>
        )}
        <TextButton className="text-meta" aria-expanded={open} onPress={onToggle}>
          {open ? "Hide the same" : "Show them"}
        </TextButton>
      </td>
    </tr>
  );
}
