"use client";

// Browse (ADR 0017 §2; DESIGN.md, Knowledge base): the server search over names, paths, signatures
// and formulas (after a 300 ms pause; under 2 characters it doesn't search), Kind and Source as
// anchored filter popovers, and a "Calls flt" chip from an entry's Show all. The filters live in the
// URL and filter in place. One polite status line says what's shown; Show more adds 50 and moves focus
// to the first new row. A stale cursor (422) starts again from the first page.
import { useRouter, useSearchParams } from "next/navigation";
import { useRef } from "react";
import { RowList } from "@/ui/row-list";
import type { NodeFilter } from "../api";
import { browseFrom, browseHref, browseStatus, listState } from "../helpers";
import { useKbNodes, useKbSources } from "../hooks";
import { useMoreFocus } from "@/ui/use-more-focus";
import { useSearchText } from "@/ui/use-search-text";
import { BrowseFilters } from "./BrowseFilters";
import { BrowseResults } from "./BrowseResults";
import { LinkedChip } from "./LinkedChip";
import { hasFooter, MoreFooter } from "./MoreFooter";

export function BrowseTab({ projectId }: { projectId: string }) {
  const router = useRouter();
  const filter = browseFrom(useSearchParams());
  const go = (next: NodeFilter) => {
    router.replace(browseHref(next), { scroll: false });
  };
  const [text, setText] = useSearchText(filter.q ?? "", (q) => {
    go({ ...filter, q });
  });
  const sources = useKbSources(projectId).data;
  const query = useKbNodes(projectId, filter);
  const { items, total } = query;
  const list = useRef<HTMLDivElement>(null);
  const markFocus = useMoreFocus(list, items.length, {
    failed: query.isFetchNextPageError,
    resetOn: JSON.stringify(filter),
  });
  const searching = query.isFetching && !query.isFetchingNextPage;
  return (
    <div ref={list}>
      <RowList
        title="Browse the index"
        headingId="kb-browse"
        meta="Search looks at names, paths, signatures and formulas"
        busy={query.isPending}
        line={
          <div className="mt-2 grid gap-3">
            <BrowseFilters text={text} onText={setText} filter={filter} sources={sources} go={go} />
            {filter.linked && (
              <LinkedChip
                projectId={projectId}
                linked={filter.linked}
                onRemove={() => {
                  go({ ...filter, q: text, linked: null });
                }}
              />
            )}
            <p role="status" className="text-meta text-ink-muted min-h-lh">
              {query.isSuccess && browseStatus({ filter, total, shown: items.length, searching })}
            </p>
          </div>
        }
        footer={
          hasFooter(query) && (
            <MoreFooter
              query={query}
              onMore={() => {
                markFocus(items.length);
              }}
            />
          )
        }
      >
        <BrowseResults
          state={listState(query)}
          error={query.error}
          retry={() => void query.refetch()}
          filter={filter}
          items={items}
        />
      </RowList>
    </div>
  );
}
