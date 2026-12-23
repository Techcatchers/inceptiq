"use client";

// A dismissed notice holding its place:
// DismissedRow's look, "Dismissed · Undo", on surface-muted, for the Undo window, paused
// while the pointer is over it. Undo takes focus only where Dismiss was pressed (`focusUndo`), so the
// other place holding the same notice never steals it. A failed Undo's error shows under it. When
// the window ends, `onClose` says whether focus was still inside, so the view can move it on.
import { useEffect, useRef } from "react";
import { TextButton } from "@/ui/button";
import { cn } from "@/ui/cn";
import { useUndoWindow } from "../useUndoWindow";

type Props = {
  as: "div" | "li";
  focusUndo: boolean;
  error: string | undefined;
  onUndo: () => void;
  /** Whether focus was inside, and the held element, to move focus on from. */
  onClose: (hadFocus: boolean, box: HTMLElement | null) => void;
  className?: string;
};

export function NoticeHeld({ as: Tag, focusUndo, error, onUndo, onClose, className }: Props) {
  const box = useRef<HTMLDivElement & HTMLLIElement>(null);
  const hover = useUndoWindow(() => {
    onClose(Boolean(box.current?.contains(document.activeElement)), box.current);
  });
  useEffect(() => {
    if (focusUndo) box.current?.querySelector("button")?.focus();
  }, [focusUndo]);
  return (
    <Tag
      ref={box}
      {...hover}
      className={cn(
        "bg-surface-muted text-meta text-ink-muted grid min-h-11 content-center",
        className,
      )}
    >
      <span className="flex items-center gap-2">
        <span>Dismissed</span>
        <span aria-hidden="true">·</span>
        {/* Underlined as a text link is (0.2em offset). */}
        <TextButton
          onPress={onUndo}
          className="min-h-6 underline decoration-1 underline-offset-[0.2em]"
        >
          <span className="text-meta">Undo</span>
        </TextButton>
      </span>
      {error && (
        <span role="alert" className="text-danger pb-2">
          {error}
        </span>
      )}
    </Tag>
  );
}
