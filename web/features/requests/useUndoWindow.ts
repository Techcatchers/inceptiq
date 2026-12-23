"use client";

// The Undo window a dismissed row or card holds:
// UNDO_MS, paused while the pointer is over it, and at least RESUME_MS
// left after it leaves. Spread the handlers on the held element; `onClose` runs when the window ends.
import { useEffect, useEffectEvent, useRef, useState } from "react";

export const UNDO_MS = 6_000;
/** After the pointer leaves, at least this long is left to reach Undo. */
const RESUME_MS = 1_500;

export function useUndoWindow(onClose: () => void) {
  const left = useRef(UNDO_MS);
  const [paused, setPaused] = useState(false);
  const close = useEffectEvent(onClose);
  useEffect(() => {
    if (paused) return;
    const started = Date.now();
    const timer = window.setTimeout(() => {
      close();
    }, left.current);
    return () => {
      window.clearTimeout(timer);
      left.current = Math.max(left.current - (Date.now() - started), RESUME_MS);
    };
  }, [paused]);
  return {
    onPointerEnter: () => {
      setPaused(true);
    },
    onPointerLeave: () => {
      setPaused(false);
    },
  };
}
