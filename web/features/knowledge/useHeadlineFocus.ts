"use client";

// A detail view's headline focus (ADR 0017 §9's a11y notes): on arrival, once its data has loaded,
// and again after a dialog's action (Retire), once the dialog has gone. React Aria restores focus in
// a frame of its own as a dialog unmounts, so the second move waits for the frame after it.
import { useEffect, useState, type RefObject } from "react";

export function useHeadlineFocus(
  title: RefObject<HTMLHeadingElement | null>,
  { loaded, dialogOpen }: { loaded: unknown; dialogOpen: boolean },
) {
  const [again, setAgain] = useState(false);
  useEffect(() => {
    if (loaded) title.current?.focus();
  }, [title, loaded]);
  useEffect(() => {
    if (!again || dialogOpen) return;
    const frame = requestAnimationFrame(() => {
      title.current?.focus();
      setAgain(false);
    });
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [title, again, dialogOpen]);
  /** After the dialog's action: focus the headline once the dialog has closed. */
  return () => {
    setAgain(true);
  };
}
