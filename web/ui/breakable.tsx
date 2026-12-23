// Text that wraps only after a "/", "." or "_" (a <wbr> at each), for long paths and identifiers in
// a narrow column, with breaking anywhere kept only as the last resort. The text stays whole in the
// DOM, so copying and screen readers get it as it is.
import { Fragment } from "react";
import { cn } from "./cn";

/** Text split after each "/", "." and "_": the parts a <wbr> goes between. */
export const breakParts = (text: string): string[] => text.split(/(?<=[/._])/);

export function Breakable({ text, className }: { text: string; className?: string }) {
  return (
    <span className={cn("wrap-anywhere", className)}>
      {breakParts(text).map((part, i) => (
        // The parts of one fixed string, in order: their index is a stable key.
        <Fragment key={i}>
          {i > 0 && <wbr />}
          {part}
        </Fragment>
      ))}
    </span>
  );
}
