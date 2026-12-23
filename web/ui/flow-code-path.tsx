// The code path (DESIGN.md, How the change flows): one table per system. The system band (its icon,
// name, file at the commit and role chips), then its functions in call order, Today and After on
// shared columns from a 44rem card (every row on the table's subgrid, so each column starts at one
// x), each row stacked below that with Today and After labels. A changed function has the Changed tag
// (`PenLine`); a step the draft calls but doesn't define has New step (`Plus`), "Not in the code yet"
// and what it reads. Each cell ends with a link to the rule steps that cite it. Under the table,
// Where the draft lands. Every word is from code's fields (flow-path-words.ts), never a model's.
import { Fragment, type ReactNode } from "react";
import { TextButton } from "./button";
import { cn } from "./cn";
import { Code, CornerDownRight, Layers, PenLine, Plus } from "./icons";
import {
  lineList,
  newText,
  newUnder,
  stepsLabel,
  todayText,
  whereText,
  type PathRowData,
} from "./flow-path-words";
import { citeFile, type Half } from "./flow-rule";
import { RoleChip, type Role } from "./role-chip";

export interface PathData {
  system_id: string;
  label: string;
  kind: "code" | "planning";
  commit: string;
  rows: PathRowData[];
  lands: { ref: string; name: string; file: string | null; at: number[] } | null;
  reads: string[];
}

const TAG =
  "text-tag bg-card ring-border-strong text-ink inline-flex w-fit items-center gap-1 rounded-sm px-1.5 font-medium ring-1 ring-inset";
const COLS =
  "@min-[44rem]:col-span-full @min-[44rem]:grid @min-[44rem]:grid-cols-subgrid @min-[44rem]:gap-x-6";

const codes = (names: readonly string[]) =>
  names.map((n, i) => (
    <Fragment key={n}>
      {i > 0 && (i === names.length - 1 ? " and " : ", ")}
      <code translate="no" className="font-mono">
        {n}
      </code>
    </Fragment>
  ));

const cap = (word: string, first: boolean) =>
  first ? word.charAt(0).toUpperCase() + word.slice(1) : word;

/** "the new step" / "2 new line items": what a changed row's draft adds under it. */
function newOnes(kids: PathRowData[], planning: boolean): string {
  const unit = planning ? "line item" : "step";
  return kids.length === 1 ? `a new ${unit}` : `${String(kids.length)} new ${unit}s`;
}

/** "Takes `user_country` too, changes at L165, and calls a new step at L179." A line item reads
 * its new line items; a function calls its new steps. */
function changedText(row: PathRowData, kids: PathRowData[], planning: boolean): ReactNode {
  const parts: ((first: boolean) => ReactNode)[] = [];
  if (row.takes.length)
    parts.push((f) => (
      <>
        {cap("takes", f)} {codes(row.takes)} too
      </>
    ));
  if (row.changed_at.length)
    parts.push((f) => `${cap("changes", f)} at ${lineList(row.changed_at)}`);
  const calls = kids.flatMap((k) => k.called_at);
  const at = calls.length ? ` at ${lineList(calls)}` : "";
  if (kids.length)
    parts.push((f) => `${cap(planning ? "reads" : "calls", f)} ${newOnes(kids, planning)}${at}`);
  if (parts.length === 0) return planning ? "Its formula changes" : "Changed by the draft";
  return parts.map((p, i) => (
    <Fragment key={i}>
      {i > 0 && (i === parts.length - 1 ? (parts.length > 2 ? ", and " : " and ") : ", ")}
      {p(i === 0)}
    </Fragment>
  ));
}

function StepsLink({
  steps,
  half,
  onPress,
}: {
  steps: number[];
  half: Half;
  onPress: (n: number) => void;
}) {
  const label = stepsLabel(steps);
  const first = Math.min(...steps);
  if (!label) return null;
  return (
    <TextButton
      className="text-meta min-h-6 whitespace-nowrap"
      aria-label={`${label}, ${half === "today" ? "today" : "after the change"}`}
      onPress={() => {
        onPress(first);
      }}
    >
      {label}
    </TextButton>
  );
}

function Formula({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <code translate="no" className="text-mono font-mono [overflow-wrap:anywhere]">
      {text}
    </code>
  );
}

function AfterCell({
  row,
  kids,
  planning,
}: {
  row: PathRowData;
  kids: PathRowData[];
  planning: boolean;
}) {
  if (row.after === "same") return <p className="text-ink-muted">No change</p>;
  const isNew = row.after === "new";
  const Icon = isNew ? Plus : PenLine;
  return (
    <>
      <span className={TAG}>
        <Icon aria-hidden="true" className="size-3 shrink-0" />
        {isNew ? "New step" : "Changed"}
      </span>
      <p className="max-w-[62ch]">
        {isNew ? newText(row) : <>{changedText(row, kids, planning)}.</>}
      </p>
      {row.reads.length > 0 && (
        <p className="text-meta text-ink-muted max-w-[62ch]">Reads the new {codes(row.reads)}</p>
      )}
      <Formula text={row.formula_after} />
    </>
  );
}

function Row({
  rows,
  index,
  planning,
  onRuleStep,
}: {
  rows: PathRowData[];
  index: number;
  planning: boolean;
  onRuleStep: (half: Half, n: number) => void;
}) {
  const row = rows[index];
  if (!row) return null;
  const where = whereText(row);
  const label = "text-meta text-ink-muted leading-[1.3125rem] font-medium @min-[44rem]:hidden";
  const cell = "grid min-w-0 content-start justify-items-start gap-1";
  return (
    <div
      role="row"
      className={cn(
        "border-hairline grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 gap-y-2 border-b py-3 last:border-b-0",
        "px-card-x @min-[44rem]:gap-y-0",
        COLS,
      )}
    >
      <div
        role="rowheader"
        className="col-span-full flex min-w-0 items-start gap-1 @min-[44rem]:col-span-1"
      >
        {row.depth > 0 && (
          <CornerDownRight
            aria-hidden="true"
            style={{ marginLeft: `${String((row.depth - 1) * 1.25)}rem` }}
            className="text-ink-subtle mt-1 size-3.5 shrink-0"
          />
        )}
        <span className="grid min-w-0">
          <code translate="no" className="text-mono font-mono font-medium [overflow-wrap:anywhere]">
            {row.name}
          </code>
          {where && <span className="text-meta text-ink-muted">{where}</span>}
        </span>
      </div>
      <span aria-hidden="true" className={label}>
        Today
      </span>
      <div role="cell" className={cell}>
        <span className="sr-only @min-[44rem]:hidden">Today: </span>
        <p className={cn("max-w-[62ch]", row.today === "absent" && "text-ink-muted")}>
          {todayText(row)}
        </p>
        <Formula text={row.formula_today} />
        <StepsLink
          steps={row.rule_steps.today}
          half="today"
          onPress={(n) => {
            onRuleStep("today", n);
          }}
        />
      </div>
      <span aria-hidden="true" className={label}>
        After
      </span>
      <div role="cell" className={cell}>
        <span className="sr-only @min-[44rem]:hidden">After: </span>
        <AfterCell row={row} kids={newUnder(rows, index)} planning={planning} />
        <StepsLink
          steps={row.rule_steps.after}
          half="after"
          onPress={(n) => {
            onRuleStep("after", n);
          }}
        />
      </div>
    </div>
  );
}

function Lands({ path, action }: { path: PathData; action: ReactNode }) {
  const { lands } = path;
  const file = lands?.file ? (citeFile(lands.file) ?? lands.file) : null;
  return (
    <div className="px-card-x border-hairline flex flex-wrap items-baseline gap-x-3 gap-y-2 border-t pt-3 pb-4">
      {lands ? (
        <p className="max-w-[72ch]">
          <strong className="font-semibold">Where the draft lands:</strong>{" "}
          {path.kind === "planning" ? (
            <>{codes([lands.name])}&apos;s formula</>
          ) : (
            <>
              {file && <>{codes([file])}, </>}in {codes([lands.name])}
            </>
          )}
          {lands.at.length > 0 && <>, at {lineList(lands.at)}</>}. It isn&apos;t applied.
        </p>
      ) : (
        <p className="text-ink-muted max-w-[72ch]">
          The run that sets the figures wrote no draft
          {path.reads.length ? (
            <>
              , so the new step isn&apos;t named. Its trace reads the proposed {codes(path.reads)}.
            </>
          ) : (
            " for this system."
          )}
        </p>
      )}
      {lands && action}
    </div>
  );
}

export function FlowCodePath({
  path,
  roles,
  onRuleStep,
  draftAction,
  outlined = false,
}: {
  path: PathData;
  roles: Role[];
  /** A row's rule-steps link: switch to The rule and focus that step. */
  onRuleStep: (half: Half, n: number) => void;
  /** View the draft, after Where the draft lands. */
  draftAction: ReactNode;
  /** Outlined: a link elsewhere ("In the flow") pointed here. */
  outlined?: boolean;
}) {
  const Icon = path.kind === "code" ? Code : Layers;
  const file = path.lands?.file ?? path.rows.find((r) => r.file)?.file ?? null;
  return (
    <section
      aria-label={path.label}
      className={cn("min-w-0", outlined && "outline-accent rounded-sm outline-2 -outline-offset-2")}
    >
      <div className="px-card-x bg-surface border-hairline flex flex-wrap items-center gap-x-2 gap-y-1 border-b py-3">
        <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
        <h3 className="font-semibold">{path.label}</h3>
        {file && (
          // A planning model has no file, and its "commit" is when its formulas were read.
          <code
            translate="no"
            className="text-meta text-ink-muted min-w-0 font-mono [overflow-wrap:anywhere]"
          >
            {file} @ {path.commit}
          </code>
        )}
        {roles.map((r) => (
          <RoleChip key={r} role={r} />
        ))}
      </div>
      <div
        role="table"
        aria-label={`${path.label}'s code path, in call order`}
        className="grid grid-cols-[minmax(0,1fr)] @min-[44rem]:grid-cols-[minmax(14rem,4fr)_minmax(0,3fr)_minmax(0,5fr)] @min-[44rem]:gap-x-6"
      >
        <div role="row" className={cn("border-hairline px-card-x hidden border-b", COLS)}>
          {["In the code, in call order", "Today", "After the change"].map((h) => (
            <span key={h} role="columnheader" className="text-meta text-ink-muted py-2 font-medium">
              {h}
            </span>
          ))}
        </div>
        {path.rows.map((r, i) => (
          <Row
            key={`${r.ref ?? r.name}:${String(i)}`}
            rows={path.rows}
            index={i}
            planning={path.kind === "planning"}
            onRuleStep={onRuleStep}
          />
        ))}
      </div>
      <Lands path={path} action={draftAction} />
    </section>
  );
}
