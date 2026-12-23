// One request in a list (DESIGN.md, Request row):
// its link over the row. Line 1 the title, at most
// 2 lines; line 2 its status (RowStatus); on the right, in a fixed column so the bars line up, the
// risk level mark. Line 3, on Involved and Archived, who raised it and the departments it involves.
// The link is described by line 2 and the risk. Requests (`columns`): from a 44rem list the ID, the
// time and the risk sit in their own tracks on row 1, baseline-aligned with the title; a search's
// hits are marked, and a hit only in the request's words adds its snippet as a line.
import { useId } from "react";
import { cn } from "@/ui/cn";
import { TextLink } from "@/ui/link";
import { RiskLevel } from "@/ui/risk-level";
import { RowListItem } from "@/ui/row-list";
import { crHref } from "../helpers";
import type { CrSummary } from "../list-schemas";
import { Marked } from "./Marked";
import { COLUMN_GRID, ROW_GRID } from "./Recent.skeleton";
import { RowColumns } from "./RowColumns";
import { RowStatus } from "./RowStatus";
import { WhoLine } from "./WhoLine";

export interface Columns {
  /** Which time the row shows: Newest sorts by when it was raised. */
  time: "updated" | "created";
  /** The search's words, lowercased (`termsOf`). */
  terms: string[];
}

/** The row's time: when it was raised under Newest, else its last update (Home's has no word). */
function timeOf(cr: CrSummary, columns: Columns | undefined) {
  if (!columns) return { at: cr.updated_at };
  return columns.time === "created"
    ? { at: cr.created_at, lead: "Raised" as const }
    : { at: cr.updated_at, lead: "Updated" as const };
}

/** A hit only in the request's words: the API's snippet round it. */
const snippetOf = (cr: CrSummary) => (cr.match?.field === "text" ? cr.match.snippet : null);

export function RequestRow({
  cr,
  archived,
  who,
  columns,
  index,
}: {
  cr: CrSummary;
  /** The Archived list: each row says where it was. */
  archived?: boolean;
  /** Line 3: who raised it and what it involves (Involved and Archived). */
  who?: boolean;
  /** Requests' row: the tag, the columns from 44rem, the search's marks. */
  columns?: Columns;
  /** Its place in the list, for Show more's focus. */
  index?: number;
}) {
  const id = useId();
  const time = timeOf(cr, columns);
  const snippet = columns ? snippetOf(cr) : null;
  const terms = columns?.terms ?? [];
  return (
    <RowListItem
      data-cr={cr.id}
      data-row={index}
      className={cn("group/row", ROW_GRID, columns && COLUMN_GRID)}
    >
      <TextLink
        href={crHref(cr.id)}
        stretched
        describedBy={`${id}-s ${id}-r`}
        // Two lines at most, ended with an ellipsis; the link's name is the whole title.
        className={cn(
          "text-ink col-span-full line-clamp-2 font-medium text-pretty no-underline group-hover/row:underline",
          columns && "@min-[44rem]:col-span-1",
        )}
      >
        <Marked text={cr.title} terms={terms} />
      </TextLink>
      <RowStatus
        id={`${id}-s`}
        cr={cr}
        archived={archived ?? false}
        terms={columns?.terms}
        time={time}
      />
      {columns && <RowColumns cr={cr} terms={terms} time={time} />}
      <RiskLevel
        id={`${id}-r`}
        risk={cr.risk}
        className={cn(
          "mt-1",
          columns && "@min-[44rem]:col-start-4 @min-[44rem]:row-start-1 @min-[44rem]:mt-0",
        )}
      />
      {who && <WhoLine cr={cr} />}
      {snippet && (
        <p className="text-meta text-ink-muted col-span-full mt-0.5 pl-5 @min-[44rem]:col-span-1 @min-[44rem]:col-start-1">
          In the request: “<Marked text={snippet} terms={terms} />”
        </p>
      )}
    </RowListItem>
  );
}
