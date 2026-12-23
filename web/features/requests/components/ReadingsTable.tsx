// Readings A–D as a table that is also the chart: basis, rate, and the payout as a bar with its value
// at the tip, scaled to the largest. Each value links to its working.
import type { MouseEvent } from "react";
import { formatEngineUsd, formatPercent } from "@/lib/numbers";
import { PayoutBar } from "@/ui/payout-bars";
import { StatusLabel } from "@/ui/status-label";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import type { Example, Reading } from "../engine-schemas";
import { deltaLine, varianceLine } from "../helpers";

export function ReadingsTable({
  rows,
  onShowWorking,
  rowId,
  approved,
}: {
  rows: { reading: Reading; example: Example }[];
  onShowWorking: (reading: string) => (event: MouseEvent) => void;
  rowId: (reading: string) => string;
  /** The reading the approved behaviour pays exactly like: its bar turns ink, labelled. */
  approved: string | null;
}) {
  const max = Math.max(0, ...rows.map((r) => r.reading.payout.payout_cents));
  const showWorking = onShowWorking;
  return (
    <Table caption="What each reading pays">
      <THead>
        <Th>Reading</Th>
        <Th num>Basis</Th>
        <Th num>Rate</Th>
        <Th>Payout by interpretation</Th>
      </THead>
      <TBody>
        {rows.map(({ reading }) => (
          <Tr key={reading.id}>
            <Td label="Reading" wide className="pl-card-x">
              <span className="block font-semibold">
                {reading.id} · {reading.title}
              </span>
              {reading.note && <span className="text-meta text-ink-muted">{reading.note}</span>}
              {reading.id === approved && (
                <StatusLabel tone="ok" className="text-meta mt-1 flex">
                  Approved
                </StatusLabel>
              )}
            </Td>
            <Td label="Basis" num>
              {formatEngineUsd(reading.payout.basis_cents)}
            </Td>
            <Td label="Rate" num>
              {formatPercent(reading.payout.rate_bp)}
            </Td>
            <Td label="Payout" wide className="pr-card-x w-2/5">
              <PayoutBar
                value={reading.payout.payout_cents}
                max={max}
                approved={reading.id === approved}
              >
                <a
                  href={`#${rowId(reading.id)}`}
                  onClick={showWorking(reading.id)}
                  className="text-accent hover:text-accent-strong font-medium underline underline-offset-[0.2em]"
                >
                  {formatEngineUsd(reading.payout.payout_cents)}
                  <span className="sr-only">: how reading {reading.id} is computed</span>
                </a>
              </PayoutBar>
              <span className="text-meta text-ink-muted mt-1 block">
                {reading.as_is
                  ? "What the systems pay today"
                  : reading.delta_cents != null && deltaLine(reading.delta_cents)}
                {varianceLine(reading.payout) && (
                  <>
                    <span className="sr-only">, stays paid</span>
                    {` · ${varianceLine(reading.payout) ?? ""}`}
                  </>
                )}
              </span>
            </Td>
          </Tr>
        ))}
      </TBody>
    </Table>
  );
}
