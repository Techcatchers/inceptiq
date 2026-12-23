"use client";

// After an action the person took (Re-run, Keep, Remove), when the run it started ends: once the tab
// goes from running (or queued) to not running, `onDone` runs once, to announce the outcome and move
// focus to it. A run that ends with no action of this page's (another person's) moves no focus.
import { useEffect, useRef } from "react";

export function useAfterRun(running: boolean, onDone: () => void): () => void {
  const armed = useRef(false);
  const was = useRef(running);
  useEffect(() => {
    if (armed.current && was.current && !running) {
      armed.current = false;
      onDone();
    }
    was.current = running;
  });
  return () => {
    armed.current = true;
  };
}

/** When a run starts (running turns true), `onStart` runs once: the tab arms its focus from the
 * state, so a run the stage started (its Re-run, or Run again on a simulation that didn't hold) moves
 * focus and is announced as one this tab started would be. */
export function useRunStart(running: boolean, onStart: () => void): void {
  const was = useRef(running);
  useEffect(() => {
    if (running && !was.current) onStart();
    was.current = running;
  });
}
