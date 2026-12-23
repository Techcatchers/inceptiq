"use client";

// One of Requests' four lists (RequestsIndex), flat in the chosen
// sort: the column label strip (the polite status and its Clear, then the column labels), then 25 rows
// and Show more, which moves focus to the first new row. While it loads, five skeleton rows on the
// real tracks; a failure takes the card's place (a failed Show more keeps the rows); an empty list
// says why, with its one way out.
import { useRef } from "react";
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { RowList } from "@/ui/row-list";
import { useMoreFocus } from "@/ui/use-more-focus";
import { LISTS, type Go, type ListState } from "../list-state";
import type { Names } from "../list-words";
import type { useCrList } from "../useCrList";
import { ListClear } from "./ListClear";
import { ListColumns, STRIP } from "./ListColumns";
import { ListEmpty } from "./ListEmpty";
import { ListMore } from "./ListMore";
import { ListStatus } from "./ListStatus";
import { termsOf } from "./Marked";
import { LIST_HEADING, RequestListSkeleton } from "./RequestList.skeleton";
import { RequestRow } from "./RequestRow";

export function RequestList({
  s,
  go,
  crs,
  names,
  project,
  pending,
}: {
  s: ListState;
  go: Go;
  crs: ReturnType<typeof useCrList>;
  names: Names;
  /** The project's name, for "in all four lists of …". */
  project: string;
  /** The project itself is still loading. */
  pending: boolean;
}) {
  const list = useRef<HTMLDivElement>(null);
  const { first, rows } = crs;
  const markFocus = useMoreFocus(list, rows.length, {
    failed: crs.isFetchNextPageError,
    resetOn: JSON.stringify(s),
  });
  const title = LISTS.find((l) => l.id === s.list)?.label ?? "";
  if (pending || crs.isPending) return <RequestListSkeleton title={title} />;
  if (!first)
    return (
      <ErrorAlert
        title="Requests didn't load"
        message={messageOf(crs.error)}
        onRetry={() => void crs.refetch()}
      />
    );
  return (
    <div ref={list} className="@container">
      <RowList
        title={title}
        headingId={LIST_HEADING}
        busy={crs.searching}
        strip={{
          status: (
            <ListStatus
              {...{ s, names }}
              all={crs.before}
              total={crs.total}
              searching={crs.searching}
            />
          ),
          actions: !crs.searching && <ListClear s={s} go={go} />,
          columns: rows.length > 0 && <ListColumns sort={s.sort} />,
          grid: STRIP,
        }}
        empty={
          rows.length === 0 && (
            <ListEmpty
              {...{ s, go, names, project }}
              counts={first.counts}
              needsYou={first.needs_you}
            />
          )
        }
        footer={
          (crs.hasNextPage || crs.isFetchNextPageError || crs.paged) && (
            <ListMore crs={crs} onMore={markFocus} />
          )
        }
      >
        {rows.map((cr, i) => (
          <RequestRow
            key={cr.id}
            cr={cr}
            index={i}
            archived={s.list === "archived"}
            who={s.list === "involved" || s.list === "archived"}
            columns={{ time: s.sort === "created" ? "created" : "updated", terms: termsOf(s.q) }}
          />
        ))}
      </RowList>
    </div>
  );
}
