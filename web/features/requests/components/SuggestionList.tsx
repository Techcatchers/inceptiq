"use client";

// The stored suggestions as a section: "Suggestions" after
// Recent (or "No requests yet. Start from a suggestion:" under the chips), LOGIQ's line, "Last updated"
// and Refresh for admins and editors, one quiet note, then the rows, each dismissed row holding its
// place with Undo for a few seconds. The first 3 show, then Show more adds 10 at a time (ui/row-list-more,
// as Recent's). A held row counts as shown, so a dismiss pulls nothing up until its hold ends; then the
// limit stays and the next row fills in. A new set (Refresh) starts again at 3.
import { formatClock } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { ShowMoreRows, useShowMore } from "@/ui/row-list-more";
import type { Suggestion, Suggestions } from "../suggest-schemas";
import { rowId, type SuggestionRows } from "../useSuggestionRows";
import { DismissedRow } from "./DismissedRow";
import { RefreshSuggestions } from "./RefreshSuggestions";
import { SuggestionRow } from "./SuggestionRow";
import { SuggestionsShell } from "./SuggestionsShell";

const INITIAL = 3;

const BY_LOGIQ = (
  <p className="text-meta text-ink-muted flex items-center gap-2">
    <AgentMark agent="LOGIQ" size="sm" />
    <span>
      Suggested by <b className="text-ink font-medium">LOGIQ</b> from your connected systems. Choose
      one to fill the box; nothing is sent.
    </span>
  </p>
);

/** A suggestion's row, or its place held with Undo. */
function rowOf(
  s: Suggestion,
  {
    rows,
    canEdit,
    onPick,
  }: { rows: SuggestionRows; canEdit: boolean; onPick: (text: string, id: string) => void },
) {
  return rows.held.has(s.id) ? (
    <DismissedRow
      key={s.id}
      id={s.id}
      onUndo={() => {
        rows.onUndo(s.id);
      }}
      onClose={(hadFocus) => {
        rows.onClose(s.id, hadFocus);
      }}
    />
  ) : (
    <SuggestionRow
      key={s.id}
      id={rowId(s.id)}
      text={s.text}
      changeType={s.change_type}
      touches={s.touches}
      onUse={() => {
        onPick(s.text, s.id);
      }}
      onDismiss={canEdit ? rows.onDismiss.bind(null, s.id) : undefined}
    />
  );
}

export function SuggestionList({
  data,
  rows,
  hasRequests,
  canEdit,
  refresh,
  note,
  live,
  say,
  onPick,
}: {
  data: Suggestions;
  rows: SuggestionRows;
  hasRequests: boolean;
  /** Admins and editors: Refresh, and dismiss on each row. */
  canEdit: boolean;
  refresh: { busy: boolean; onPress: () => void } | null;
  note: string | null;
  live: string;
  /** Announce in the section's live region (`live`). */
  say: (text: string) => void;
  onPick: (text: string, suggestionId: string) => void;
}) {
  const paging = useShowMore(rows.shown.length, {
    initial: INITIAL,
    say,
    resetOn: data.generated_at,
    focus: (i) => {
      const s = rows.shown[i];
      if (s) document.getElementById(rowId(s.id))?.focus();
    },
  });
  return (
    <SuggestionsShell
      title={
        hasRequests || rows.shown.length === 0
          ? "Suggestions"
          : "No requests yet. Start from a suggestion:"
      }
      live={live}
      note={note ? { text: note } : null}
      controls={
        refresh && (
          <>
            {data.generated_at && (
              <span>
                Last updated{" "}
                <time dateTime={data.generated_at} className="tabular-nums">
                  {formatClock(data.generated_at)}
                </time>
              </span>
            )}
            <RefreshSuggestions label="Refresh" {...refresh} />
          </>
        )
      }
      // None stored yet (the empty section): no line about choosing one.
      line={rows.shown.length > 0 || rows.noneLeft ? BY_LOGIQ : null}
      footer={paging.more && <ShowMoreRows onPress={paging.more} />}
    >
      {rows.shown.slice(0, paging.shown).map((s) => rowOf(s, { rows, canEdit, onPick }))}
    </SuggestionsShell>
  );
}
