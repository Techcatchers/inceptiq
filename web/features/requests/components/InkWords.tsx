// Words in ink at 500 inside a muted line (the terms that matched, the people named): "search,
// request", or with `and`, "Ola Nwosu and Kenji Watanabe"; file names in mono. The joins are Intl's, in
// the line's tone.
import { Fragment } from "react";

const COMMAS = new Intl.ListFormat("en-GB", { type: "unit", style: "short" });
const AND = new Intl.ListFormat("en-GB", { type: "conjunction" });

export function InkWords({
  words,
  and = false,
  mono = false,
}: {
  words: string[];
  and?: boolean;
  /** File names and other identifiers: mono, never translated. */
  mono?: boolean;
}) {
  return (
    <>
      {(and ? AND : COMMAS).formatToParts(words).map((part, i) =>
        part.type === "element" ? (
          // The parts of one fixed list, in order: their index is a stable key.
          mono ? (
            <code key={i} translate="no" className="text-ink font-mono">
              {part.value}
            </code>
          ) : (
            <span key={i} className="text-ink font-medium">
              {part.value}
            </span>
          )
        ) : (
          <Fragment key={i}>{part.value}</Fragment>
        ),
      )}
    </>
  );
}
