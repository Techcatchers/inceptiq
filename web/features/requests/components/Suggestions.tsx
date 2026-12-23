"use client";

// Home's suggestions (ADR 0009 §7): a few changes LOGIQ drew
// from what the project has synced, after Recent, or under the chips when there are no requests. Never
// general examples (nothing that isn't drawn from the project's systems).
// Choosing one fills the box; nothing is sent. Suggestions never block Home: nothing shows a viewer
// until something is stored (and nothing at all on an error), while admins and editors see the
// section with Refresh and one quiet line.
// Admins and editors refresh and dismiss; viewers see the list alone. One polite live region says
// what changed: each event, each new note, and a refreshed set arriving.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { useCanEdit } from "@/lib/auth/can";
import type { Suggestions as Data } from "../suggest-schemas";
import { PREPARING as PREPARING_TEXT, suggestionsNote, suggestionsView } from "../suggest-helpers";
import { useSuggestionRows } from "../useSuggestionRows";
import { useRefreshSuggestions, useSuggestions } from "../useSuggestions";
import { SuggestionList } from "./SuggestionList";
import { SuggestionsSkeleton } from "./Suggestions.skeleton";
import { SUGGESTIONS_H, SuggestionsShell } from "./SuggestionsShell";

const PREPARING = { text: PREPARING_TEXT, preparing: true };

/** The live region's text. `say` clears it first, so the same words twice are announced twice. */
function useLive() {
  const [live, setLive] = useState("");
  return {
    live,
    setLive,
    say: (text: string) => {
      setLive("");
      queueMicrotask(() => {
        setLive(text);
      });
    },
  };
}

/** Refresh: busy while it's sent or a run is preparing. `updated` once a ready set with another time
 * than the one on screen when it was pressed arrives; `heard` ends that, once it's announced. */
function useRefresh(projectId: string, data: Data | undefined) {
  const refresh = useRefreshSuggestions(projectId);
  const [from, setFrom] = useState<{ at: string | null } | null>(null);
  return {
    busy: refresh.isPending || data?.state === "preparing",
    error: refresh.isError ? messageOf(refresh.error) : null,
    updated: from !== null && data?.state === "ready" && data.generated_at !== from.at,
    heard: () => {
      setFrom(null);
    },
    onPress: () => {
      setFrom({ at: data?.generated_at ?? null });
      refresh.mutate();
    },
  };
}

/** Adjusted while rendering (no effect): a new note, or the refreshed set arriving, is announced
 * once. A row's own note (`said`) was already announced by the row. */
function useAnnounce(
  note: string | null,
  {
    said,
    refresh,
    setLive,
  }: {
    said: string | null;
    refresh: { updated: boolean; heard: () => void };
    setLive: (text: string) => void;
  },
) {
  const [heard, setHeard] = useState<string | null>(null);
  if (refresh.updated) {
    refresh.heard();
    setLive("Suggestions updated.");
  } else if (note !== heard) {
    setHeard(note);
    if (note && note !== said) setLive(note);
  }
}

export function Suggestions({
  projectId,
  hasRequests,
  onPick,
}: {
  projectId: string;
  hasRequests: boolean;
  /** Fill the box: the text, and the suggestion's ID. */
  onPick: (text: string, suggestionId: string) => void;
}) {
  const query = useSuggestions(projectId);
  const canEdit = useCanEdit("ChangeRequest");
  const { live, setLive, say } = useLive();
  const data = query.data;
  const rows = useSuggestionRows(projectId, data?.items ?? [], { headingId: SUGGESTIONS_H, say });
  const refresh = useRefresh(projectId, data);
  const view = suggestionsView({
    data,
    pending: query.isPending,
    shown: rows.shown.length,
    noneLeft: rows.noneLeft,
    hasRequests,
    canEdit,
  });
  // The empty section is the list with no rows, so Refresh keeps its focus when the set arrives.
  const listed = view === "list" || view === "empty" ? data : undefined;
  const note = listed
    ? suggestionsNote(listed, {
        rowNote: rows.note,
        refreshError: refresh.error,
        busy: refresh.busy,
        noneLeft: rows.noneLeft,
        empty: view === "empty",
      })
    : null;
  useAnnounce(note, { said: rows.note, refresh, setLive });
  const controls = canEdit ? { busy: refresh.busy, onPress: refresh.onPress } : null;

  if (view === "none") return null;
  if (view === "loading" || view === "preparing")
    return (
      <SuggestionsShell title="No requests yet" busy note={view === "preparing" ? PREPARING : null}>
        <SuggestionsSkeleton />
      </SuggestionsShell>
    );
  if (!listed) return null;
  return (
    <SuggestionList
      data={listed}
      rows={rows}
      hasRequests={hasRequests}
      canEdit={canEdit}
      refresh={controls}
      note={note}
      live={live}
      say={say}
      onPick={onPick}
    />
  );
}
