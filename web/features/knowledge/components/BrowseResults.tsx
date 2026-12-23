// Browse's rows, by state: the skeleton rows, the inline error, no match (what search covers and what
// to try), or the entries.
import { EmptyState } from "@/ui/empty-state";
import type { NodeFilter } from "../api";
import { searchable } from "../helpers";
import type { KbNode } from "../schemas";
import { BrowseRowsSkeleton } from "./BrowseTab.skeleton";
import { EntryRow } from "./EntryRow";
import { QueryFailed } from "./QueryFailed";

export function BrowseResults({
  state,
  error,
  retry,
  filter,
  items,
}: {
  state: "pending" | "error" | "success";
  error: unknown;
  retry: () => void;
  filter: NodeFilter;
  items: KbNode[];
}) {
  if (state === "pending") return <BrowseRowsSkeleton />;
  if (state === "error")
    return (
      <li className="px-card-x py-3">
        <QueryFailed error={error} retry={retry} title="Browse didn't load" />
      </li>
    );
  if (items.length === 0)
    return (
      <li className="px-card-x py-3">
        <EmptyState
          title={
            searchable(filter.q)
              ? `Nothing matches “${filter.q?.trim() ?? ""}”`
              : "No entry matches these filters"
          }
        >
          Search looks at names, paths, signatures and formulas. Try a shorter word, or choose All
          kinds and All sources.
        </EmptyState>
      </li>
    );
  return items.map((node, i) => <EntryRow key={node.id} node={node} index={i} />);
}
