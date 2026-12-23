"use client";

// The stage's run timer (DESIGN.md, Run timer): the elapsed time beside a running line, m:ss then
// h:mm:ss in tabular numerals, counted once a second from `since` in the browser with no request for
// the clock. role="timer", so it's never announced; the start is in its title and screen-reader text.
// Stopping freezes it.
import { useEffect, useState } from "react";
import { formatTime } from "@/lib/dates";
import { formatElapsed, secondsBetween } from "../run";

const TICK_MS = 1_000;

/** Now, once a second while `ticking`; frozen at its last value otherwise. */
function useNow(ticking: boolean): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!ticking) return;
    const timer = setInterval(() => {
      setNow(Date.now());
    }, TICK_MS);
    return () => {
      clearInterval(timer);
    };
  }, [ticking]);
  return now;
}

export function StageTimer({ since, frozen }: { since: string; frozen: boolean }) {
  const now = useNow(!frozen);
  const start = formatTime(since);
  const elapsed = formatElapsed(secondsBetween(since, now));
  return (
    <span title={`Started ${start}`} className="text-ink-muted ml-2 font-medium tabular-nums">
      {frozen ? elapsed : <span role="timer">{elapsed}</span>}
      <span className="sr-only">, started at {start}</span>
    </span>
  );
}
