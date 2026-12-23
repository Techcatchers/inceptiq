// Under the composer, once a Home suggestion filled the box: one quiet line. Its status region stays
// mounted so the line is announced when it appears; empty, it takes no room in the composer's grid.
import { Info } from "@/ui/icons";

export function PrefilledLine({ shown }: { shown: boolean }) {
  return (
    <p
      role="status"
      // -mt-1: 0.75rem under the box, as in the design (the composer's gap is 1rem).
      className="text-meta text-ink-muted -mt-1 flex items-start gap-2 empty:absolute"
    >
      {shown && (
        <>
          <Info aria-hidden="true" className="text-ink-subtle mt-[0.0625rem] size-3.5 shrink-0" />
          <span>
            Filled in from a suggestion. Edit it as you like; nothing is sent until you press Enter.
          </span>
        </>
      )}
    </p>
  );
}
