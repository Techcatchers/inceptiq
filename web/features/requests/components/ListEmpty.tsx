// Why a Requests list is empty, inside its card under the strip (list-words' `emptyOf`), with its one
// way out: Describe a change on Home, Show it in Completed (keeps the search), Clear search, Show
// every request (the toggle off) or Remove the filter.
import { Button, ButtonLink } from "@/ui/button";
import type { CrList } from "../list-schemas";
import { onTab, type Go, type ListState } from "../list-state";
import { emptyOf, type EmptyAction, type Names } from "../list-words";

function labelOf(a: Exclude<EmptyAction, { kind: "home" }>): string {
  if (a.kind === "tab") return a.label;
  if (a.kind === "clear_q") return "Clear search";
  return a.kind === "needs_off" ? "Show every request" : "Remove the filter";
}

function patchOf(a: EmptyAction): Partial<ListState> {
  if (a.kind === "tab") return onTab(a.list);
  if (a.kind === "clear_q") return { q: "" };
  if (a.kind === "needs_off") return { needsYou: false };
  return a.kind === "remove" ? { [a.filter]: null } : {};
}

export function ListEmpty({
  s,
  go,
  counts,
  needsYou,
  names,
  project,
}: {
  s: ListState;
  go: Go;
  counts: CrList["counts"];
  /** The tab's requests that need you, as searched. */
  needsYou: number;
  names: Names;
  project: string;
}) {
  const empty = emptyOf(s, { counts, needsYou, names, project });
  return (
    <>
      <h3 className="text-title text-ink font-semibold">{empty.title}</h3>
      <p className="text-ink-muted max-w-[64ch]">{empty.body}</p>
      {empty.actions.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2">
          {empty.actions.map((a) =>
            a.kind === "home" ? (
              <ButtonLink key="home" variant="secondary" href="/">
                Describe a change on Home
              </ButtonLink>
            ) : (
              <Button
                key={a.kind === "tab" ? a.list : a.kind}
                variant="secondary"
                onPress={() => {
                  go(patchOf(a), a.kind === "tab" ? "push" : undefined);
                }}
              >
                {labelOf(a)}
              </Button>
            ),
          )}
        </div>
      )}
    </>
  );
}
