// The Decisions tab's rows, by state: skeleton rows, the inline error, the state's own empty words
// ("No decision is retired."), or the rows.
import { RowListItemsSkeleton } from "@/ui/row-list.skeleton";
import { EmptyState } from "@/ui/empty-state";
import type { DecisionState } from "../decisions";
import type { KbDecisionRow } from "../schemas";
import { DecisionRow } from "./DecisionRow";
import { QueryFailed } from "./QueryFailed";

const EMPTY: Record<DecisionState, string> = {
  in_force: "No decision is in force.",
  superseded: "No decision is superseded.",
  retired: "No decision is retired.",
};

export function DecisionResults({
  state,
  error,
  retry,
  rows,
  q,
  which,
  projectName,
}: {
  state: "pending" | "error" | "success";
  error: unknown;
  retry: () => void;
  rows: KbDecisionRow[];
  q: string | null;
  which: DecisionState;
  /** Set while "This project's requests" filters. */
  projectName: string | null;
}) {
  if (state === "pending") return <RowListItemsSkeleton />;
  if (state === "error")
    return (
      <li className="px-card-x py-3">
        <QueryFailed error={error} retry={retry} title="The decisions didn't load" />
      </li>
    );
  if (rows.length === 0)
    return (
      <li className="px-card-x py-3">
        <EmptyState title={q ? `No decision matches “${q}”` : EMPTY[which]}>
          {projectName
            ? `Only decisions decided or reused on ${projectName}'s requests are shown.`
            : "Decisions come from the answers on requests, and stay until a new answer or an admin replaces them."}
        </EmptyState>
      </li>
    );
  return rows.map((row, i) => <DecisionRow key={row.id} row={row} index={i} />);
}
