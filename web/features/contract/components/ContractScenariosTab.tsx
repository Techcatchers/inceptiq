"use client";

// Scenarios: the scenarios in the contract with their expected
// outcomes (the runs' majority, one run breaking ties; on a two-run contract each system's picked run), what each exercises, where its record came from and how
// the runs agreed; then the ones left out, each with its reason and every run's figure.
import { AgreementMark } from "@/ui/agreement-mark";
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { ExactValue } from "@/ui/exact-value";
import { ProvenanceBadge } from "@/ui/provenance-badge";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { useContractView } from "../context";
import {
  agreementLabel,
  outputLabel,
  outputNames,
  outputFigure,
  provenanceOf,
  scenarioAgreement,
} from "../helpers";
import { DecisionTags } from "./DecisionTags";
import { LeftOutCard } from "./LeftOutCard";

const KIND = { normal: "Normal", boundary: "Boundary", exception: "Exception" };

export function ContractScenariosTab() {
  const { contract, sim } = useContractView();
  const names = outputNames(contract, sim);
  const marks = sim && scenarioAgreement(sim);
  const k = sim?.runs.length ?? 0;
  const canonical = (sim?.canonical ?? 0) + 1;
  return (
    <>
      <Card>
        <CardHeader className="pb-3">
          <CardTitle>In the contract</CardTitle>
          <span className="text-meta text-ink-muted ml-auto">
            {contract.outcomes.length} scenarios · expected outcomes:{" "}
            {contract.picks.length
              ? "from each system's picked run"
              : `the runs' majority${sim ? `; run ${String(canonical)} breaks ties` : ""}`}
          </span>
        </CardHeader>
        <Table
          caption="The scenarios in the contract, with their expected outcomes"
          className="border-hairline border-t"
        >
          <THead>
            <Th>Scenario</Th>
            <Th>Decisions</Th>
            {names.map((n) => (
              <Th key={n} num>
                {outputLabel(n)}
              </Th>
            ))}
            {sim && <Th>Runs</Th>}
          </THead>
          <TBody>
            {contract.outcomes.map((o) => {
              const s = sim?.scenarios.find((x) => x.id === o.scenario);
              const mark = marks?.get(o.scenario);
              const from = s && provenanceOf(s, sim?.systems ?? []);
              return (
                <Tr key={o.scenario}>
                  <Td wide className="min-w-56">
                    <span className="block font-medium">
                      {o.scenario}
                      {s && ` · ${s.title}`}
                    </span>
                    {s && (
                      <span className="mt-1 flex flex-wrap items-center gap-1.5">
                        <span className="text-tag bg-surface-muted rounded-sm px-1.5 font-medium">
                          {KIND[s.kind]}
                        </span>
                        {from && <ProvenanceBadge kind={from.kind} from={from.from} />}
                      </span>
                    )}
                  </Td>
                  <Td label="Decisions">{s && <DecisionTags labels={s.exercises} />}</Td>
                  {names.map((n) => (
                    <Td key={n} label={outputLabel(n)} num>
                      {/* A missing output is null: "–". */}
                      <ExactValue {...outputFigure(n, o.outputs, sim, contract)} />
                    </Td>
                  ))}
                  {sim && (
                    <Td label="Runs">
                      {mark && (
                        <AgreementMark agreement={mark.agreement}>
                          {agreementLabel(mark, k)}
                        </AgreementMark>
                      )}
                    </Td>
                  )}
                </Tr>
              );
            })}
          </TBody>
        </Table>
      </Card>
      {contract.excluded.length > 0 && <LeftOutCard />}
    </>
  );
}
