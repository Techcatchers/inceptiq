// A Requests row's column cells, from a 44rem list (DESIGN.md, Request row: Columns): the ID in mono
// at meta size, ink-muted, with a Jira key under it in ink-subtle, then the time, on row 1 beside the
// title. Hidden from screen readers: line 2 says them once.
import type { CrSummary } from "../list-schemas";
import { idHit, Whole } from "./Marked";
import { RowTime } from "./RowTime";

export function RowColumns({
  cr,
  terms,
  time,
}: {
  cr: CrSummary;
  terms: string[];
  time: { at: string; lead?: "Updated" | "Raised" };
}) {
  const key = cr.external?.key;
  return (
    <>
      <span
        aria-hidden="true"
        translate="no"
        data-col="id"
        className="text-meta text-ink-muted hidden self-start pt-0.5 font-mono whitespace-nowrap @min-[44rem]:col-start-2 @min-[44rem]:row-span-2 @min-[44rem]:row-start-1 @min-[44rem]:block"
      >
        <Whole text={cr.id} hit={idHit(cr.id, terms)} />
        {key && (
          <span className="text-ink-subtle block">
            <Whole text={key} hit={terms.includes(key.toLowerCase())} />
          </span>
        )}
      </span>
      <span
        aria-hidden="true"
        data-col="time"
        className="text-meta text-ink-muted hidden whitespace-nowrap @min-[44rem]:col-start-3 @min-[44rem]:row-start-1 @min-[44rem]:block"
      >
        <RowTime {...time} />
      </span>
    </>
  );
}
