// A duration on the Timeline: "1 min 10 s" on screen, "1 minute 10 seconds" to screen readers.
import { formatDuration, formatDurationWords } from "@/lib/dates";

export function Duration({ seconds }: { seconds: number }) {
  return (
    <>
      <span aria-hidden="true">{formatDuration(seconds)}</span>
      <span className="sr-only">{formatDurationWords(seconds)}</span>
    </>
  );
}
