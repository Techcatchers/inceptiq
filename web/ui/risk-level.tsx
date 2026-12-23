// The risk level mark (DESIGN.md, the request-rows design): a request row's quiet risk, in
// its fixed right column. Five rising bars filled to the level, then "3 · Medium", never colour alone.
// Levels 1 and 2 stay ink-muted; 3 to 5 rise yellow, orange, red, at 500. With no risk yet it reads "Not
// assessed". Never "provisional": the CR page's RiskBadge keeps that. Level and label are the API's.
import { cn } from "./cn";

const HEIGHTS = ["h-1.5", "h-2", "h-2.5", "h-2.75", "h-3"];

const TONE: Record<number, { bar: string; words: string }> = {
  1: { bar: "bg-ink-muted", words: "text-ink-muted" },
  2: { bar: "bg-ink-muted", words: "text-ink-muted" },
  3: { bar: "bg-risk-medium-bar", words: "text-risk-medium font-medium" },
  4: { bar: "bg-risk-high", words: "text-risk-high font-medium" },
  5: { bar: "bg-risk-very-high", words: "text-risk-very-high font-medium" },
};

export function RiskLevel({
  risk,
  id,
  className,
}: {
  risk: { level: number; label: string } | null;
  /** For the row link's aria-describedby. */
  id?: string;
  className?: string;
}) {
  const base = "text-meta flex items-start gap-1.5 whitespace-nowrap tabular-nums";
  if (!risk)
    return (
      <span id={id} className={cn(base, "text-ink-subtle", className)}>
        <span>
          <span className="sr-only">Risk </span>Not assessed
        </span>
      </span>
    );
  const tone = TONE[risk.level] ?? TONE[1];
  return (
    <span
      id={id}
      title={`Risk ${String(risk.level)} of 5 · ${risk.label}`}
      className={cn(base, tone?.words, className)}
    >
      <span
        aria-hidden="true"
        className="mt-0.5 grid h-3 grid-cols-[repeat(5,0.1875rem)] items-end gap-0.5"
      >
        {HEIGHTS.map((h, i) => (
          <span
            key={h}
            className={cn(
              "block rounded-[0.0625rem]",
              h,
              i < risk.level ? tone?.bar : "bg-hairline",
            )}
          />
        ))}
      </span>
      <span>
        <span className="sr-only">Risk </span>
        {risk.level} · {risk.label}
      </span>
    </span>
  );
}
