"use client";

// A dismissed suggestion's place in the list: a muted row,
// "Dismissed · Undo", for the Undo window (useUndoWindow), paused while the pointer is over it. Undo
// takes focus when it appears. When the window closes, `onClose` says whether focus was still on it,
// so the list can move focus on.
import { useEffect, useRef } from "react";
import { TextButton } from "@/ui/button";
import { RowListItem } from "@/ui/row-list";
import { useUndoWindow } from "../useUndoWindow";

export function DismissedRow({
  id,
  onUndo,
  onClose,
}: {
  /** The suggestion's ID, on the row, so a failed dismiss can tell whether focus is here. */
  id: string;
  onUndo: () => void;
  onClose: (hadFocus: boolean) => void;
}) {
  const row = useRef<HTMLLIElement>(null);
  const hover = useUndoWindow(() => {
    onClose(Boolean(row.current?.contains(document.activeElement)));
  });
  useEffect(() => {
    row.current?.querySelector("button")?.focus();
  }, []);
  return (
    <RowListItem
      still
      ref={row}
      data-dismissed={id}
      {...hover}
      className="text-meta text-ink-muted bg-surface flex min-h-11 items-center gap-2"
    >
      <span>Dismissed</span>
      <span aria-hidden="true">·</span>
      {/* Underlined as a text link is (0.2em offset). */}
      <TextButton
        onPress={onUndo}
        className="min-h-6 underline decoration-1 underline-offset-[0.2em]"
      >
        <span className="text-meta">Undo</span>
      </TextButton>
    </RowListItem>
  );
}
