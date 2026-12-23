// Show more under Requests' rows: the next 25, focus on the
// first new row (the caller's useMoreFocus), and "Showing 50 of 61" in a polite region, which stays
// once every row shows so the last count is heard; a failed page keeps the rows and puts its error
// here, with Try again.
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { ShowMoreRows } from "@/ui/row-list-more";
import type { useCrList } from "../useCrList";

export function ListMore({
  crs,
  onMore,
}: {
  crs: ReturnType<typeof useCrList>;
  /** Before the next page is asked for, with the index its first row will have. */
  onMore: (at: number) => void;
}) {
  const fetchNext = crs.fetchNextPage;
  if (crs.isFetchNextPageError)
    return (
      <div className="py-2">
        <ErrorAlert
          title="The next requests didn't load"
          message={messageOf(crs.error)}
          onRetry={() => void fetchNext()}
        />
      </div>
    );
  return (
    <div className="flex items-center gap-3">
      {crs.hasNextPage && (
        <ShowMoreRows
          onPress={() => {
            onMore(crs.rows.length);
            void fetchNext();
          }}
        />
      )}
      <span role="status" className="text-meta text-ink-muted">
        Showing {crs.rows.length} of {crs.total}
      </span>
    </div>
  );
}
