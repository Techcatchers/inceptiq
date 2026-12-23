"use client";

// "What each reading pays" (the simulate-contract design): readings A–D with basis, rate and
// payout, the payout column the chart (one neutral series, value at the tip). Each value links to the
// engine's working, which opens "How each is computed" and focuses its row. Every figure is the
// engine's (list_examples); the web only formats it.
import { useState, type MouseEvent } from "react";
import { formatTime } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { EvidenceList } from "@/ui/evidence-list";
import { ShowMore } from "@/ui/show-more";
import { StatusLabel } from "@/ui/status-label";
import type { Example } from "../engine-schemas";
import { creditLine, dealLine, formulaOf, readingsOf, sourcesOf } from "../helpers";
import { ReadingsTable } from "./ReadingsTable";

const rowId = (reading: string) => `working-${reading}`;

export function ReadingsCard({
  examples,
  approved,
  stale,
}: {
  examples: Example[];
  /** The reading the approved behaviour matches, once approved. */
  approved: string | null;
  /** The engine's last run failed: these are the last numbers it gave. */
  stale: boolean;
}) {
  const [open, setOpen] = useState(false);
  const rows = readingsOf(examples);
  const hero = rows[0]?.example;
  const others = [...new Set(rows.filter((r) => r.example !== hero).map((r) => r.example))];
  const showWorking = (reading: string) => (event: MouseEvent) => {
    event.preventDefault();
    setOpen(true);
    requestAnimationFrame(() => document.getElementById(rowId(reading))?.focus());
  };
  return (
    <Card variant="focus">
      <CardHeader>
        <AgentMark agent="PROTOLAB" size="sm" />
        <CardTitle>What each reading pays</CardTitle>
        {stale && hero && (
          <StatusLabel tone="warn" className="text-meta ml-auto">
            Stale · {formatTime(hero.computed_at)}
          </StatusLabel>
        )}
      </CardHeader>
      <CardBody>
        {hero && <p>{dealLine(hero)}</p>}
        {others.map((e) => (
          <p key={e.id} className="text-ink-muted">
            {rows
              .filter((r) => r.example === e)
              .map((r) => `Reading ${r.reading.id}`)
              .join(", ")}
            : {dealLine(e)} {creditLine(e)}
          </p>
        ))}
      </CardBody>
      <ReadingsTable rows={rows} onShowWorking={showWorking} rowId={rowId} approved={approved} />
      <CardFooter className="grid justify-stretch">
        <ShowMore label="How each is computed" open={open} onOpenChange={setOpen}>
          <EvidenceList
            rows={rows.map(({ reading }) => ({
              id: rowId(reading.id),
              label: reading.id,
              formula: formulaOf(reading.payout),
              sources: sourcesOf(reading.payout),
            }))}
          />
        </ShowMore>
        {hero && (
          <p className="text-meta text-ink-muted">
            Every payout computed by the engine · {formatTime(hero.computed_at)}
          </p>
        )}
      </CardFooter>
    </Card>
  );
}
