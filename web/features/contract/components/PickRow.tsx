// One system's row in How the figures were chosen: the system, the run (its label and alias), how it
// was chosen (the two-run mark, who chose and the scores) and the first reason, or why nothing was.
import { AgreementMark, type TwoRunMark } from "@/ui/agreement-mark";
import { Td, Tr } from "@/ui/table";
import type { Contract } from "../schemas";

type ContractPick = Contract["picks"][number];

const MARK: Record<ContractPick["verdict"], TwoRunMark> = {
  agree: "agree",
  clear: "differ",
  close_call: "close_call",
  single: "single",
};

const VERDICT: Record<ContractPick["verdict"], string> = {
  agree: "Runs agreed",
  clear: "Runs differed",
  close_call: "Close call",
  single: "One run",
};

/** "scored 11.5 to 7" from a by-run record, the chosen run's first. */
function scores(values: Record<string, number> | null, run: number | null): string | null {
  const a = values?.[String(run ?? 1)];
  const b = values?.[String(3 - (run ?? 1))];
  return a !== undefined && b !== undefined ? `scored ${String(a)} to ${String(b)}` : null;
}

/** "the evaluator", "higher total" (the runs agreed, so the total decided), "Mei Tanaka chose ·
 * D3"; the scores under it when there are some. */
function how(p: ContractPick): { who: string; score: string | null } {
  const substance = scores(p.substance, p.run);
  const of12 = substance && `${substance}, of ${String(p.substance_max)}`;
  if (p.by === "answer") {
    const who = p.answered_by ? `${p.answered_by.display_name} chose` : "chosen";
    return { who: p.question_label ? `${who} · ${p.question_label}` : who, score: of12 };
  }
  if (p.by === "code") return { who: "code's choice", score: null };
  if (p.by === "single") return { who: "not cross-checked", score: null };
  if (p.verdict === "agree") return { who: "higher total", score: scores(p.total, p.run) };
  return { who: "the evaluator", score: of12 };
}

export function PickRow({ pick: p, contract }: { pick: ContractPick; contract: Contract }) {
  const h = how(p);
  const run = p.run === null ? undefined : contract.runs[p.run - 1];
  const why = p.left_out
    ? "Close call: the runs read it differently and nobody chose"
    : (p.reasons[0]?.text ?? "");
  return (
    <Tr>
      <Td wide>
        <span className="font-medium">
          {contract.systems.find((s) => s.id === p.system)?.label ?? p.system}
        </span>
      </Td>
      <Td label="Run">
        {run ? (
          <>
            <span className="font-semibold">{run.label}</span>{" "}
            <code translate="no" className="text-meta text-ink-muted font-mono">
              {run.model}
            </code>
          </>
        ) : (
          <span className="text-ink-muted">None</span>
        )}
      </Td>
      <Td label="How">
        <AgreementMark agreement={MARK[p.verdict]} why={h.score}>
          {VERDICT[p.verdict]} · {h.who}
        </AgreementMark>
      </Td>
      <Td label="Why">
        <span className="max-w-[60ch]">{why}</span>
      </Td>
    </Tr>
  );
}
