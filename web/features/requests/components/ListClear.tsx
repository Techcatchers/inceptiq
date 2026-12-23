// The status line's way back (DESIGN.md, Requests: Status line): a ghost Clear search, Clear filters
// or Clear all, in ink at meta size; none while nothing is hidden.
import { Button } from "@/ui/button";
import type { Go, ListState } from "../list-state";
import { clearLabel } from "../list-words";

export function ListClear({ s, go }: { s: ListState; go: Go }) {
  const clear = clearLabel(s);
  if (!clear) return null;
  return (
    <Button
      variant="ghost"
      className="text-ink text-meta -my-1 h-7 px-2"
      onPress={() => {
        go({ q: clear === "Clear filters" ? s.q : "", needsYou: false, waiting: null, by: null });
      }}
    >
      {clear}
    </Button>
  );
}
