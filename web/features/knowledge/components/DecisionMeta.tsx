// The decision page's meta line: "D-0142 · In force · decided 6 days ago in CR-0991", "Superseded by
// D-0184 · 2 days ago", or after a retire, "Retired by Sofia Lindqvist · just now" with CircleMinus.
// Event times are relative, exact on hover.
import { CircleMinus } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { decisionStatusWord } from "../decisions";
import { crHref } from "../helpers";
import type { KbDecision } from "../schemas";
import { Ago } from "./Ago";

export function DecisionMeta({ data }: { data: KbDecision }) {
  const d = data.decision;
  const retired = data.events.findLast((e) => e.type === "retired");
  if (d.status === "retired" && retired)
    return (
      <span className="inline-flex flex-wrap items-center gap-1">
        <CircleMinus aria-hidden="true" className="size-3.5" />
        {d.id} · Retired by {retired.by?.display_name ?? "an admin"} · <Ago at={retired.at} />
      </span>
    );
  // A supersede is a retire event naming its replacement; an answer's supersede has no event, so
  // the line falls back to when it was decided.
  const replaced =
    d.status === "superseded" ? data.events.findLast((e) => e.superseded_by) : undefined;
  return (
    <>
      {d.id} · {decisionStatusWord(d.status)}
      {replaced?.superseded_by ? (
        <>
          {" "}
          by {replaced.superseded_by} · <Ago at={replaced.at} />
        </>
      ) : (
        <>
          {" "}
          · decided <Ago at={d.at} />
        </>
      )}
      {d.cr && (
        <>
          {" "}
          in <TextLink href={crHref(d.cr)}>{d.cr}</TextLink>
        </>
      )}
    </>
  );
}
