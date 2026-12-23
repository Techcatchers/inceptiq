// The rule (DESIGN.md, How the change flows): what the request does, step by step, Today and After
// the change side by side from a 44rem card (5fr 7fr) and stacked below it, each an ordered list of
// the picked run's own lines. A branch step leads with its condition (`when`, weight 600, with
// `CornerDownRight`), its text and tags on a 1.25rem indent. Each step's meta row holds its tags
// (`tags`, the caller's DecisionTag and AssumedTag) and its cite as line numbers only, the file in
// screen-reader text (the lede names it once). Several systems give one pair per system, under its
// name and role chips. Each step has an id (`ruleStepId`) and tabIndex -1, so the code path can focus
// it. Lines are model-written text: shown as text.
import type { ReactNode } from "react";
import { cn } from "./cn";
import { CornerDownRight } from "./icons";
import { RoleChip, type Role } from "./role-chip";

export interface RuleCite {
  ref: string;
  lines: number[];
}
export interface RuleLine {
  text: string;
  when?: string | null;
  decisions?: string[];
  params?: string[];
  cites?: RuleCite[];
}
export interface RuleSystem {
  id: string;
  label: string;
  roles: Role[];
  today: RuleLine[];
  after: RuleLine[];
}
export type Half = "today" | "after";

/** A step's element id: `rule-erp-t3` is ERPNext's third step today, `rule-erp-a2` after. */
export const ruleStepId = (system: string, half: Half, n: number) =>
  `rule-${system}-${half === "today" ? "t" : "a"}${String(n)}`;

/** "L139–L147": a line range, or one line. */
export const linesText = (lines: readonly number[]) => {
  const [a, b] = lines;
  if (a === undefined) return "";
  return b === undefined || b === a ? `L${String(a)}` : `L${String(a)}–L${String(b)}`;
};

/** The file a cite's ref names, by its last path part (`lyrics.py`); null for a line item. */
export const citeFile = (ref: string) => {
  const path = ref.split("#")[0] ?? "";
  return path.includes("/") || path.includes(".py") ? (path.split("/").pop() ?? null) : null;
};

function Cite({ cites }: { cites: RuleCite[] }) {
  const shown = cites.filter((c) => c.lines.length > 0);
  if (shown.length === 0) return null;
  const file = citeFile(shown[0]?.ref ?? "");
  return (
    <span className="text-meta text-ink-muted whitespace-nowrap">
      {file && <span className="sr-only">{file}, </span>}
      {shown.map((c) => linesText(c.lines)).join(", ")}
    </span>
  );
}

function Step({
  id,
  n,
  line,
  half,
  tags,
}: {
  id: string;
  n: number;
  line: RuleLine;
  half: Half;
  tags: ReactNode;
}) {
  const indent = line.when ? "pl-5" : undefined;
  return (
    <li
      id={id}
      tabIndex={-1}
      className="focus-visible:outline-accent grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-2 rounded-sm outline-none focus-visible:outline-2 focus-visible:outline-offset-4"
    >
      <span
        aria-hidden="true"
        className="text-meta text-ink-subtle row-span-3 pr-0.5 text-right leading-[1.3125rem] font-medium tabular-nums"
      >
        {n}
      </span>
      {line.when && (
        <p className="flex max-w-[62ch] items-start gap-1 font-semibold">
          <CornerDownRight
            aria-hidden="true"
            className="text-ink-subtle mt-0.5 size-3.5 shrink-0"
          />
          {line.when}
        </p>
      )}
      <p className={cn("max-w-[62ch]", half === "today" && "text-ink-muted", indent)}>
        {line.text}
      </p>
      <p className={cn("mt-1 flex flex-wrap items-center gap-x-2 gap-y-1", indent)}>
        {tags}
        <Cite cites={line.cites ?? []} />
      </p>
    </li>
  );
}

const EMPTY =
  "PROTOLAB didn't describe this system's logic in words. The code path and the trace still show it.";

function Column({
  system,
  half,
  tags,
}: {
  system: RuleSystem;
  half: Half;
  tags: (line: RuleLine) => ReactNode;
}) {
  const lines = system[half];
  return (
    <section
      className={cn(
        "px-card-x min-w-0 pt-4 pb-6",
        half === "after" && "border-hairline @max-[44rem]:border-t @min-[44rem]:border-l",
      )}
    >
      <h3 className="mb-3 font-semibold">{half === "today" ? "Today" : "After the change"}</h3>
      {lines.length === 0 ? (
        <p className="text-ink-muted max-w-[62ch]">{EMPTY}</p>
      ) : (
        <ol className="grid gap-4">
          {lines.map((line, i) => (
            <Step
              // Lines are in the API's order and may repeat text.
              key={i}
              id={ruleStepId(system.id, half, i + 1)}
              n={i + 1}
              line={line}
              half={half}
              tags={tags(line)}
            />
          ))}
        </ol>
      )}
    </section>
  );
}

export function FlowRule({
  systems,
  tags,
}: {
  systems: RuleSystem[];
  /** A step's tags: its decisions and assumed params. */
  tags: (line: RuleLine) => ReactNode;
}) {
  const named = systems.length > 1;
  return (
    <div className="divide-hairline grid divide-y">
      {systems.map((s) => (
        <div key={s.id} className="min-w-0">
          {named && (
            <div className="px-card-x bg-surface border-hairline flex flex-wrap items-center gap-x-2 gap-y-1 border-b py-3">
              <h3 className="font-semibold">{s.label}</h3>
              {s.roles.map((r) => (
                <RoleChip key={r} role={r} />
              ))}
            </div>
          )}
          <div className="grid grid-cols-[minmax(0,1fr)] @min-[44rem]:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <Column system={s} half="today" tags={tags} />
            <Column system={s} half="after" tags={tags} />
          </div>
        </div>
      ))}
    </div>
  );
}
