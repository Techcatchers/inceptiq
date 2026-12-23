// The suggestion rows while they're prepared or load, inside the real list's header: the shared
// list's placeholder rows (text, then the touches line). Pure markup.
import { RowListItemsSkeleton } from "@/ui/row-list.skeleton";

export function SuggestionsSkeleton() {
  return <RowListItemsSkeleton />;
}
