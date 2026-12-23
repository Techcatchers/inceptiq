// A server-paged list's footer (Browse, Decisions): Show more while there's a next page, or, when the
// next page failed for any reason but a stale cursor (which starts the list again), an inline
// ErrorAlert whose Try again asks for that page again.
import { messageOf } from "@/lib/api/client";
import { ErrorAlert } from "@/ui/error-alert";
import { ShowMoreRows } from "@/ui/row-list-more";
import { isStatus } from "../helpers";

export interface Paged {
  hasNextPage: boolean;
  isFetchNextPageError: boolean;
  error: unknown;
  fetchNextPage: () => Promise<unknown>;
}

export function MoreFooter({ query, onMore }: { query: Paged; onMore: () => void }) {
  if (query.isFetchNextPageError && !isStatus(query.error, 422))
    return (
      <div className="py-2">
        <ErrorAlert
          title="The next page didn't load"
          message={messageOf(query.error)}
          onRetry={() => void query.fetchNextPage()}
        />
      </div>
    );
  return (
    <ShowMoreRows
      onPress={() => {
        onMore();
        void query.fetchNextPage();
      }}
    />
  );
}

/** Whether the footer has anything to show. */
export const hasFooter = (query: Paged) =>
  query.hasNextPage || (query.isFetchNextPageError && !isStatus(query.error, 422));
