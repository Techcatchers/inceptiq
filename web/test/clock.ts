// For a test that reads a fixed November fixture as "… ago": formatRelative turns anything older
// than 7 days into a plain date, so a fixed date ages out with the calendar (two tests did on
// 20 Nov). Pins Date alone (timers stay real) for the rest of the test.
import { onTestFinished, vi } from "vitest";

export function pinToday(now = "2026-11-15T12:00:00Z"): void {
  vi.useFakeTimers({ toFake: ["Date"], shouldAdvanceTime: true, now: new Date(now) });
  onTestFinished(() => {
    vi.useRealTimers();
  });
}
