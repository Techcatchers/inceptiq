// A request row's line 2 (DESIGN.md, Request row): the stage's icon hanging in a 1.25rem indent, its
// words, then the time and the ID (and a Jira key), which never break inside and, under a 30rem card,
// drop to their own line. Home's words are in ink at 500 when the next step is yours. On Requests
// (`columns`) a Needs you tag leads them instead, the words stay ink-muted, and from a 44rem list the
// time and IDs are for screen readers only: the columns show them.
import { cn } from "@/ui/cn";
import { FlatTag } from "@/ui/flat-tag";
import { DOT } from "../helpers";
import type { CrSummary } from "../list-schemas";
import { currentIndex, rowWords, STEP_NAME } from "../stage";
import { idHit, Whole } from "./Marked";
import { RowTime } from "./RowTime";
import { StageIcon } from "./StageIcon";

export function RowStatus({
  id,
  cr,
  archived,
  terms,
  time,
}: {
  id: string;
  cr: CrSummary;
  archived: boolean;
  /** Requests' row: the search's words; absent, Home's. */
  terms?: string[];
  time: { at: string; lead?: "Updated" | "Raised" };
}) {
  const requests = terms !== undefined;
  // The Jira key only on Requests: Home's Recent keeps its line as it was.
  const key = requests ? cr.external?.key : undefined;
  return (
    // pl-5: the 0.875rem icon and a 0.375rem gap, so wrapped words hang on their own first word.
    <p
      id={id}
      className={cn(
        "text-meta text-ink-muted relative mt-1 pl-5 text-pretty",
        requests && "@min-[44rem]:row-start-2",
      )}
    >
      <span className="absolute top-[0.0625rem] left-0 flex">
        <StageIcon stage={cr.stage} size="sm" />
      </span>
      <span className={cn(!requests && cr.needs_you && "text-ink font-medium")}>
        {requests && cr.needs_you && (
          <FlatTag className="mr-1.5 align-[0.0625rem]">Needs you</FlatTag>
        )}
        <span className="sr-only">
          Step {currentIndex(cr.stage) + 1} of 4, {STEP_NAME[cr.stage.step]}:{" "}
        </span>
        {rowWords(cr.stage, archived)}
      </span>
      <span className={cn("@max-[30rem]:block", requests && "@min-[44rem]:sr-only")}>
        <span className="@max-[30rem]:hidden">{DOT}</span>
        <RowTime {...time} />
        {DOT}
        <span translate="no" className="text-mono font-mono whitespace-nowrap">
          <Whole text={cr.id} hit={idHit(cr.id, terms ?? [])} />
        </span>
        {key && (
          <>
            {DOT}
            <span translate="no" className="text-mono font-mono whitespace-nowrap">
              <Whole text={key} hit={(terms ?? []).includes(key.toLowerCase())} />
            </span>
          </>
        )}
      </span>
    </p>
  );
}
