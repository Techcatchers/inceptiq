"use client";

// A scenario's (or a tried record's) Today, After and Runs cells (DESIGN.md, Scenarios table): every
// declared output in order, each named when there are several, with one figure for every system
// unless they differ, then per system; After adds "unchanged" when nothing moved; a left-out row reads
// "–" and "Left out"; Runs is the agreement mark with its why and, when LOGIQ asked about what the
// scenario exercises, a link to answer it. Money is tabular and right-aligned. Every figure is the
// API's, formatted.
import { crHref } from "@/features/requests/helpers";
import { AgreementMark } from "@/ui/agreement-mark";
import { TextLink } from "@/ui/link";
import { Td } from "@/ui/table";
import { useSimulateView } from "../context";
import { markLabel, type Figures } from "../helpers";
import { FigureList } from "./FigureList";

export function FigureCells({ f, asked = [] }: { f: Figures; asked?: string[] }) {
  const { id, sim } = useSimulateView();
  const left = f.mark?.agreement === "disagree" && !asked.length;
  return (
    <>
      <Td label="Today" num>
        <FigureList shown={f.today} className="font-medium" />
      </Td>
      <Td label="After" num>
        {left ? (
          <>
            <span className="block">–</span>
            <span className="text-meta text-ink-muted block">Left out</span>
          </>
        ) : (
          <>
            <FigureList shown={f.after} />
            {f.unchanged && <span className="text-meta text-ink-muted block">unchanged</span>}
          </>
        )}
      </Td>
      <Td label="Runs">
        {f.mark && (
          <span className="grid justify-items-start gap-0.5">
            <AgreementMark agreement={f.mark.agreement} why={f.why}>
              {markLabel(sim, f.mark)}
            </AgreementMark>
            {asked.map((label) => (
              <TextLink key={label} href={crHref(id, "foryou")} className="text-meta">
                LOGIQ asked {label}
              </TextLink>
            ))}
          </span>
        )}
      </Td>
    </>
  );
}
