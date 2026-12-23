"use client";

// Conformance: every scenario against every system, each column
// titled with its system, its role and the source its today was read from. A cell opens its evidence
// (&cell=S1.erp in the URL). A left-out scenario reads "Not checked · the runs disagree". Before the
// first run, the card says when it runs. A system a later contract replaced (ADR 0015 §6) says so
// under its column title, with a link to that contract; the title and footer count only what's still
// checked here.
import { formatDayTime } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { ConformanceMatrix } from "@/ui/conformance-matrix";
import { EmptyState } from "@/ui/empty-state";
import { Split } from "@/ui/icons";
import { matrixColumns, matrixRows, notRunHere, totalsLine } from "../conformance";
import { useContractView } from "../context";
import { commitTitle, shortCommit } from "../helpers";
import { replacedOf } from "../inherits";
import { ContractLink } from "./ContractLink";
import { EvidenceCard } from "./EvidenceCard";
import { LEFT_OUT } from "./LeftOutCard";
import { ReplacedNote } from "./ReplacedNote";
import { RunChecks } from "./RunChecks";

export function ConformanceTab() {
  const { contract, sim, params, setParams } = useContractView();
  const totals = totalsLine(contract);
  if (!contract.conformance || !totals)
    return (
      <Card>
        <CardHeader>
          <AgentMark agent="PACTIQ" />
          <CardTitle>Conformance</CardTitle>
        </CardHeader>
        <CardBody>
          <EmptyState title="Not run yet">
            Conformance runs once every signature is in: each system&apos;s today, derived from its
            source, checked against every scenario in the contract.
          </EmptyState>
        </CardBody>
      </Card>
    );
  const rows = matrixRows(contract, sim, (scenario) => (
    <span className="inline-flex flex-wrap items-center gap-1.5 font-semibold">
      <Split aria-hidden="true" className="text-warning size-4 shrink-0" />
      Not checked · the runs disagree
      <ContractLink tab="scenarios" focus={LEFT_OUT}>
        Why<span className="sr-only"> {scenario} was left out</span>
      </ContractLink>
    </span>
  ));
  return (
    <>
      <Card>
        <CardHeader>
          <AgentMark agent="PACTIQ" />
          <CardTitle>Conformance: {totals}</CardTitle>
        </CardHeader>
        <CardBody>
          <p className="max-w-[72ch]">
            Each cell runs that system&apos;s today logic, derived from its source, against the
            contract.
          </p>
          {contract.conformance.rederived?.map((r) => (
            <p key={`${r.system}@${r.commit}`} className="text-meta text-ink-muted">
              {contract.systems.find((s) => s.id === r.system)?.label ?? r.system} re-derived{" "}
              {commitTitle(r.commit) ? "as of" : "at"}{" "}
              <code translate="no" className="font-mono" title={commitTitle(r.commit)}>
                {shortCommit(r.commit)}
              </code>{" "}
              · {formatDayTime(r.at)}
            </p>
          ))}
        </CardBody>
        <div className="border-hairline border-t">
          <ConformanceMatrix
            caption="Conformance: every scenario against every system"
            columns={matrixColumns(contract).map((c) => {
              const by = replacedOf(contract, c.id);
              return by ? { ...c, note: <ReplacedNote by={by} /> } : c;
            })}
            rows={rows}
            selected={params.get("cell")}
            onSelect={(row, column) => {
              setParams({ cell: `${row}.${column}` });
            }}
          />
        </div>
        <CardFooter>
          <span className="text-meta text-ink-muted">
            {contract.conformance_at
              ? `Run ${formatDayTime(contract.conformance_at)}`
              : "Not run yet"}{" "}
            · after each new commit and nightly
            {notRunHere(contract)}
          </span>
          <RunChecks />
        </CardFooter>
      </Card>
      <EvidenceCard />
    </>
  );
}
