"use client";

// A two-run scenario's Runs cell: its worst cell's mark. "Runs agree";
// "Runs differ · Run 2 picked" with Show Run 1's figure (aria-expanded, aria-controls; the text
// flips to Hide); "Close call" with the system and its question, linked to For you; "One run".
// While the evaluator scores (§12.15): "The evaluator is choosing" where the runs differ, and "Runs
// agree · provisional" where their figures agree within tolerance but aren't identical.
import { useId, useState } from "react";
import { AgreementMark } from "@/ui/agreement-mark";
import { TextButton } from "@/ui/button";
import { cn } from "@/ui/cn";
import { ChevronDown } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { useSimulateView } from "../context";
import { choosing, provisionalAgree } from "../evaluating";
import type { Cell, CrSimulation } from "../schemas";
import { answerHref, labelOf, pickOf, runFiguresText } from "../two-runs";

const other = (cell: Cell) => cell.dissent?.[0]?.run ?? (cell.picked === 1 ? 2 : 1);

/** The Runs cell: the worst mark, and the toggle or the question it points at. */
export function RunsMark({ sim, cell }: { sim: CrSimulation; cell: Cell }) {
  const { id } = useSimulateView();
  const [open, setOpen] = useState(false);
  const panel = useId();
  const mark = cell.two ?? "agree";
  if (choosing(sim, cell))
    return (
      <AgreementMark agreement="differ" why={labelOf(sim, cell.system)}>
        The evaluator is choosing
      </AgreementMark>
    );
  if (provisionalAgree(sim, cell))
    return <AgreementMark agreement="agree">Runs agree · provisional</AgreementMark>;
  if (mark === "agree") return <AgreementMark agreement="agree">Runs agree</AgreementMark>;
  if (mark === "single") return <AgreementMark agreement="single">One run</AgreementMark>;
  if (mark === "close_call") {
    const q = pickOf(sim, cell.system)?.question;
    return (
      <AgreementMark
        agreement="close_call"
        why={
          <>
            {labelOf(sim, cell.system)}
            {q && (
              <>
                {" · "}
                <TextLink href={answerHref(id, q)}>asked as {q.label}</TextLink>
              </>
            )}
          </>
        }
      >
        Close call
      </AgreementMark>
    );
  }
  const n = other(cell);
  return (
    <span className="grid justify-items-start gap-0.5">
      <AgreementMark agreement="differ">Runs differ · Run {cell.picked} picked</AgreementMark>
      <TextButton
        className="text-meta"
        aria-expanded={open}
        aria-controls={panel}
        onPress={() => {
          setOpen((now) => !now);
        }}
      >
        {open ? "Hide" : "Show"} Run {n}&apos;s figure
        <ChevronDown
          aria-hidden="true"
          className={cn("size-3.5 motion-safe:transition-transform", open && "rotate-180")}
        />
      </TextButton>
      <span id={panel} hidden={!open} className="text-meta">
        Run {n}: <span className="font-medium tabular-nums">{runFiguresText(sim, cell, n)}</span>
      </span>
    </span>
  );
}
