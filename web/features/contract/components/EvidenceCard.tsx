"use client";

// A conformance cell's evidence: its status in words, what that
// system does today against what the contract expects, the decisions it breaks, the cited source and
// both traces. A cell waiting on new structure names the proposed objects it waits for; a replaced
// system's cell says where it's checked now (ReplacedEvidence).
import { formatLines } from "@/features/requests/helpers";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { cellsOf, differing, traceText } from "../conformance";
import { useContractView } from "../context";
import {
  atCommit,
  commitTitle,
  outputLabel,
  outputExact,
  scenarioTitle,
  sourceLabel,
  sourceTitle,
} from "../helpers";
import type { ConformanceCell, Contract, ContractSystem } from "../schemas";
import { DecisionTags } from "./DecisionTags";
import { ReplacedEvidence } from "./ReplacedEvidence";

/** Why a cell didn't run; `commit` is the one its system was last read at. */
const notRun = (commit: string) => ({
  disagree: " · the runs disagree",
  close_call: " · a close call nobody decided",
  failed: " · its sandbox call failed",
  left_out: " · left out of the contract",
  refused: " · the logic read at the new commit didn't pass its checks",
  refs_gone: commitTitle(commit)
    ? ` · what the contract cites is gone ${atCommit(commit)}`
    : ` · what the contract cites isn't ${atCommit(commit)} any more`,
  // ADR 0015 §6: a later contract's close replaced the system; ReplacedEvidence says where it's checked.
  replaced: " here · replaced",
  none: "",
});

function statusOf(cell: ConformanceCell, sys: ContractSystem) {
  const commit = sys.source.slice(sys.source.indexOf("@") + 1);
  if (cell.status === "pass") return { tone: "ok" as const, words: "Pass" };
  if (cell.status === "fail") {
    const outputs = differing(cell);
    return {
      tone: "bad" as const,
      words: outputs.length
        ? `Fail · ${outputs.join(", ")} ${outputs.length === 1 ? "differs" : "differ"}`
        : cell.breaks.length
          ? `Fail · breaks ${cell.breaks.join(", ")}`
          : cell.diff?.length
            ? "Fail · the structure found isn't as proposed"
            : "Fail",
    };
  }
  if (cell.status === "waits_structure")
    return {
      tone: "stated" as const,
      words: `Not checked · waits for proposed ${(cell.waits_for ?? []).join(", ")}`,
    };
  return {
    tone: "stated" as const,
    words: `Not checked${notRun(commit)[cell.reason ?? "none"]}`,
  };
}

/** A proposed object found but different (act 6): one line per difference, as the API wrote it. */
const diffList = (label: string, diff: string[] = []) =>
  diff.length > 0 && (
    <div className="grid gap-1">
      <p>Found in {label}, but not as proposed:</p>
      <ul className="text-meta grid gap-0.5 font-mono break-words">
        {diff.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  );

/** The open cell (&cell=S1.erp) with its system and its status in words; null when none is open. */
function picked(contract: Contract, param: string | null) {
  const [scenario = "", system = ""] = (param ?? "").split(".");
  const cell = cellsOf(contract, system).find((c) => c.scenario === scenario);
  const sys = contract.systems.find((s) => s.id === system);
  return cell && sys ? { scenario, cell, sys, status: statusOf(cell, sys) } : null;
}

const traceLine = (trace: unknown) => traceText(trace) ?? "No trace";

export function EvidenceCard() {
  const { contract, sim, params } = useContractView();
  const open = picked(contract, params.get("cell"));
  const outputs = (o: ConformanceCell["as_is"]) =>
    o
      ? Object.entries(o)
          .map(([k]) => `${outputLabel(k)} ${outputExact(k, o, sim, contract)}`)
          .join(" · ")
      : "nothing";
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence</CardTitle>
        {open && (
          <span className="text-meta text-ink-muted ml-auto">
            {open.scenario} × {open.sys.label}
          </span>
        )}
      </CardHeader>
      <CardBody>
        {open?.cell.reason === "replaced" ? (
          <>
            <StatusLabel tone="idle" className="font-medium whitespace-normal">
              {open.status.words}
            </StatusLabel>
            <ReplacedEvidence system={open.sys} />
          </>
        ) : open ? (
          <>
            <StatusLabel tone={open.status.tone} className="whitespace-normal">
              {open.status.words}
            </StatusLabel>
            <p className="max-w-[72ch]">
              {open.sys.label} today returns {outputs(open.cell.as_is)}. The contract expects{" "}
              {outputs(open.cell.to_be)}.
            </p>
            {diffList(open.sys.label, open.cell.diff)}
            {open.cell.breaks.length > 0 && (
              <ul className="grid gap-1">
                {open.cell.breaks.map((label) => (
                  <li key={label} className="flex items-baseline gap-2">
                    <DecisionTags labels={[label]} />
                    {contract.decisions.find((d) => d.label === label)?.value ?? ""}
                  </li>
                ))}
              </ul>
            )}
            <dl className="text-meta grid gap-x-6 gap-y-1 sm:grid-cols-[8rem_minmax(0,1fr)]">
              {open.cell.cites.length > 0 && (
                <>
                  <dt className="text-ink-muted">Source</dt>
                  <dd className="font-mono break-all">
                    {open.cell.cites
                      .map((c) => `${c.ref} ${formatLines(c.lines).join(", ")}`)
                      .join("; ")}
                  </dd>
                </>
              )}
              <dt className="text-ink-muted">Read at</dt>
              <dd className="font-mono break-all" title={sourceTitle(open.sys.source)}>
                {sourceLabel(open.sys.source)}
              </dd>
              <dt className="text-ink-muted">Today, run 1</dt>
              <dd className="font-mono break-words">{traceLine(open.cell.traces.as_is)}</dd>
              <dt className="text-ink-muted">Contract, run 1</dt>
              <dd className="font-mono break-words">{traceLine(open.cell.traces.to_be)}</dd>
            </dl>
            <p className="text-meta text-ink-muted">{scenarioTitle(open.scenario, sim)}</p>
          </>
        ) : (
          <p className="text-ink-muted">Pick a cell in the matrix to see its evidence.</p>
        )}
      </CardBody>
    </Card>
  );
}
