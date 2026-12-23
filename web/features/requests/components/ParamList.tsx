// The parameter list (DESIGN.md, in the Approve card): a hairline box of rows, each parameter with its
// value at weight 500, then where it comes from, in meta: the request's words (Ticket), a decision's
// tag, the cited lines (Code), the signed contract it was kept from (FileText, ADR 0015 §4), or
// "Not decided" (CircleHelp) for a question LOGIQ asked or a value nobody decided. Values are the
// API's, shown as given.
import type { ReactNode } from "react";
import { formatValue } from "@/lib/numbers";
import { CircleHelp, Code, FileText, Ticket } from "@/ui/icons";
import { DecisionTags } from "@/features/contract/components/DecisionTags";
import type { CrSimulation } from "@/features/simulate/schemas";

type Param = CrSimulation["params"][number];

const ICON = "size-3 shrink-0";
const text = (v: unknown) => (typeof v === "string" ? v : "");

/** "CR-1042 v2" (FromContract's label) as ADR 0015 §4 words it: "CR-1042's contract v2". */
function contractOf(label: string): string {
  const [cr, version] = label.split(" v");
  return version ? `${cr ?? label}'s contract v${version}` : label;
}

/** Where a param comes from (core/agents/protolab/params.py's ParamSource), in words. */
function sourceOf(source: Param["source"]): ReactNode {
  if ("request" in source)
    return (
      <>
        <Ticket aria-hidden="true" className={ICON} />
        The request: &ldquo;{text(source.request)}&rdquo;
      </>
    );
  if ("decision" in source)
    return (
      <>
        <DecisionTags labels={[text(source.decision)]} /> Decided
      </>
    );
  if ("cite" in source) {
    const lines = Array.isArray(source.lines) ? source.lines.map(String) : [];
    const range =
      lines.length > 1 ? `L${lines[0] ?? ""}–L${lines.at(-1) ?? ""}` : `L${lines[0] ?? ""}`;
    return (
      <>
        <Code aria-hidden="true" className={ICON} />
        <span translate="no" className="font-mono break-all">
          {text(source.cite)}
        </span>{" "}
        {range}
      </>
    );
  }
  if ("contract" in source)
    return (
      <>
        <FileText aria-hidden="true" className={ICON} />
        From {contractOf(text(source.contract))}
      </>
    );
  if ("question" in source)
    return (
      <>
        <CircleHelp aria-hidden="true" className={ICON} />
        Not decided · LOGIQ asked <DecisionTags labels={[text(source.question)]} />
      </>
    );
  return (
    <>
      <CircleHelp aria-hidden="true" className={ICON} />
      Assumed, not decided
    </>
  );
}

export function ParamList({ params }: { params: Param[] }) {
  if (params.length === 0) return null;
  return (
    <ul
      aria-label="Where each value comes from"
      className="border-hairline divide-hairline grid divide-y rounded-md border"
    >
      {params.map((p) => (
        <li
          key={p.name}
          className="grid items-baseline gap-x-4 gap-y-1 px-3 py-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]"
        >
          <span className="min-w-0">
            <code translate="no" className="text-mono font-mono break-all">
              {p.name}
            </code>{" "}
            <span className="font-medium tabular-nums">{formatValue(p.value)}</span>
          </span>
          <span className="text-meta text-ink-muted flex min-w-0 flex-wrap items-center gap-1">
            {sourceOf(p.source)}
          </span>
        </li>
      ))}
    </ul>
  );
}
