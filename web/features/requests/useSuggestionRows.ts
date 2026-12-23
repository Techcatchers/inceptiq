"use client";

// Dismiss with Undo on Home's suggestions. The POST goes at
// once and the row turns into "Dismissed · Undo" for its window, held in its place even if a read in
// the meantime no longer lists it. Undo puts it back and focuses it (DELETE). Every call for one row
// waits for the one before, so a POST and its DELETE never cross. When the window closes, the row
// leaves the page and the cached set, and focus still on it moves to the next row, the one before, or
// the heading. A failed dismiss brings the row back; a failed undo leaves it dismissed. Each says so in
// one quiet note, and every change is announced through `say`.
import { useEffect, useRef, useState } from "react";
import type { Suggestion } from "./suggest-schemas";
import { neighbour } from "./suggest-helpers";
import { useDismissSuggestion, useForgetSuggestion } from "./useSuggestions";

export const rowId = (id: string) => `suggestion-${id}`;

/** A row in its Undo window: the row itself, and where it stood when it was dismissed. */
type Held = { row: Suggestion; at: number };

function without<K, V>(map: ReadonlyMap<K, V>, key: K): ReadonlyMap<K, V> {
  const next = new Map(map);
  next.delete(key);
  return next;
}

/** The listed rows, with every held one put back where it stood (if a read has dropped it). */
function withHeld(items: Suggestion[], held: ReadonlyMap<string, Held>): Suggestion[] {
  const rows = [...items];
  for (const [id, { row, at }] of [...held].sort((a, b) => a[1].at - b[1].at)) {
    if (!rows.some((s) => s.id === id)) rows.splice(Math.min(at, rows.length), 0, row);
  }
  return rows;
}

/** Whether focus is on this row (or its Undo), or nowhere: then it may be moved for the person. */
function holdsFocus(id: string): boolean {
  const active = document.activeElement;
  if (!active || active === document.body) return true;
  const row = document.getElementById(rowId(id))?.closest("li");
  const gone = document.querySelector(`[data-dismissed="${CSS.escape(id)}"]`);
  return Boolean(row?.contains(active) ?? gone?.contains(active));
}

export function useSuggestionRows(
  pid: string,
  items: Suggestion[],
  { headingId, say }: { headingId: string; say: (text: string) => void },
) {
  const dismiss = useDismissSuggestion(pid);
  const forget = useForgetSuggestion(pid);
  const [held, setHeld] = useState<ReadonlyMap<string, Held>>(new Map());
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [note, setNote] = useState<string | null>(null);
  const chain = useRef(new Map<string, Promise<unknown>>());
  const focusNext = useRef<string | null>(null);
  useEffect(() => {
    const target = focusNext.current;
    if (!target) return;
    focusNext.current = null;
    document.getElementById(target)?.focus();
  });

  const shown = withHeld(items, held).filter((s) => !gone.has(s.id));
  /** Run `call` for this row once the one before it has settled. */
  const inTurn = (id: string, call: () => Promise<void>) => {
    const run = (chain.current.get(id) ?? Promise.resolve()).then(call);
    chain.current.set(
      id,
      run.catch(() => undefined),
    );
    return run;
  };
  /** Where focus goes once `id` leaves: the next row still offered, the one before, or the heading. */
  const after = (id: string) => {
    const next = neighbour(
      shown.map((s) => s.id),
      id,
      (other) => other !== id && !held.has(other),
    );
    return next ? rowId(next) : headingId;
  };
  const leave = (id: string) => {
    setHeld((h) => without(h, id));
    setGone((g) => new Set(g).add(id));
    forget(id);
  };

  return {
    shown,
    held,
    note,
    /** Every suggestion the page held was dismissed: say so until reload. */
    noneLeft: gone.size > 0 && shown.length === 0,
    onDismiss: (id: string) => {
      const at = shown.findIndex((s) => s.id === id);
      const row = shown[at];
      if (!row) return;
      setHeld((h) => new Map(h).set(id, { row, at }));
      setNote(null);
      say("Dismissed. Undo is available for a few seconds.");
      inTurn(id, () => dismiss.mutateAsync({ id })).catch(() => {
        if (holdsFocus(id)) focusNext.current = rowId(id);
        setHeld((h) => without(h, id));
        setGone((g) => new Set([...g].filter((x) => x !== id)));
        setNote("Couldn't dismiss that one. Try again.");
        say("Couldn't dismiss that one. Try again.");
      });
    },
    onUndo: (id: string) => {
      setHeld((h) => without(h, id));
      focusNext.current = rowId(id);
      say("Suggestion restored.");
      inTurn(id, () => dismiss.mutateAsync({ id, undo: true })).catch(() => {
        if (holdsFocus(id)) focusNext.current = after(id);
        leave(id);
        setNote("Couldn't undo. It stays dismissed.");
        say("Couldn't undo. It stays dismissed.");
      });
    },
    onClose: (id: string, hadFocus: boolean) => {
      if (hadFocus) focusNext.current = after(id);
      leave(id);
    },
  };
}

export type SuggestionRows = ReturnType<typeof useSuggestionRows>;
