// Why PROTOLAB's frame was refused, for an admin, just below the failed banner (not in its alert: up
// to 20 long lines). Plain text from the API, rendered as text, never HTML.
const REFUSALS_ID = "simulate-refusals";

/** The frame's refusals, for an admin: a lead and a list it labels. A long name wraps anywhere. */
export function RefusalList({ lines }: { lines: string[] }) {
  return (
    <div className="grid max-w-[68ch] gap-1">
      <p id={REFUSALS_ID} className="font-semibold">
        Why PROTOLAB&apos;s run was refused
      </p>
      <ul aria-labelledby={REFUSALS_ID} className="grid list-disc gap-1 pl-5">
        {lines.map((line, i) => (
          // Lines may repeat, and the list never reorders.
          <li key={i} className="[overflow-wrap:anywhere]">
            {line}
          </li>
        ))}
      </ul>
    </div>
  );
}
