// A cell's figures, one line each: every declared output named when there are several, per system
// when they differ. Each line wraps inside its own column (Td `num` keeps a line whole), so a long
// value never runs into the next one; a value moves to the next line with its unit and breaks inside
// only when longer than the cell (CR-1063). A text figure (an enum's or a str's code) wraps after a
// "_" or "." first (CR-1061, 23 Nov). A rounded figure shows its exact value on hover and to screen
// readers (ExactValue).
import { Breakable } from "@/ui/breakable";
import { cn } from "@/ui/cn";
import { ExactValue } from "@/ui/exact-value";
import type { Shown } from "../helpers";

/** `className` styles each value; the output's and system's names before it stay meta. */
export function FigureList({
  shown,
  className = "font-medium",
}: {
  shown: Shown[];
  className?: string;
}) {
  return shown.map((s) => (
    <span
      key={`${s.label ?? ""}:${s.system ?? "all"}`}
      className="block [overflow-wrap:anywhere] whitespace-normal"
    >
      {(s.label ?? s.system) && (
        <span className="text-meta text-ink-muted font-normal">
          {[s.label, s.system].filter(Boolean).join(" · ")}{" "}
        </span>
      )}
      <span translate="no" className={cn("inline-block", className)}>
        {s.wraps ? (
          <Breakable text={s.text} className="whitespace-normal" />
        ) : (
          <ExactValue text={s.text} exact={s.exact} />
        )}
      </span>
    </span>
  ));
}
