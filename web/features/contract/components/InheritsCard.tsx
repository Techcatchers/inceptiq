"use client";

// "Changes CR-1042's contract v2" (ADR 0015 §5; the approved change-this design, screens
// 16 and 17), on the Overview after the Sign or Waiting card: one card per system of a signed version
// this contract re-asserts and, once it closes, replaces. PACTIQ's mark, a code-written line of what
// changes, who signs because of it, then the changed scenarios (the not explained first), the ones
// that stay the same behind Show them (in place), and the ones left out. Frozen at build: the API's.
import { useState } from "react";
import { When } from "@/features/requests/components/When";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { Info } from "@/ui/icons";
import { Table, TBody, Th, THead } from "@/ui/table";
import { useContractView, useFocusTarget } from "../context";
import { contractName } from "@/features/simulate/inherited";
import { changedOf, inheritsAnchor, inheritsLine, sameOf, signersLine } from "../inherits";
import type { Inherits } from "../schemas";
import { InheritsLeftOutRow } from "./InheritsLeftOutRow";
import { InheritsRow } from "./InheritsRow";
import { InheritsSameBand } from "./InheritsSameBand";

/** With nothing changed, this many of the same show before Show them. */
const SHOWN_SAME = 3;

export function InheritsCard({ entry }: { entry: Inherits }) {
  const { contract } = useContractView();
  const anchor = inheritsAnchor(entry);
  useFocusTarget(anchor);
  const [open, setOpen] = useState(false);
  const changed = changedOf(entry);
  const same = sameOf(entry);
  const shownSame = open ? same : changed.length ? [] : same.slice(0, SHOWN_SAME);
  const hidden = same.slice(shownSame.length);
  const v = `v${String(entry.version)}`;
  return (
    <Card
      id={anchor}
      tabIndex={-1}
      className="focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <CardHeader>
        <AgentMark agent="PACTIQ" />
        <CardTitle>
          {/* The parent's title on hover: the meta line keeps to the system and when it closed. */}
          <span title={`${entry.cr}: ${entry.title}`}>
            Changes {contractName(entry.cr, entry.version)}
          </span>
        </CardTitle>
        <span className="text-meta text-ink-muted ml-auto">
          {entry.label} · approved <When at={entry.closed_at} />
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[68ch]">{inheritsLine(entry, contract.status === "signed")}</p>
        <p className="text-meta flex max-w-[68ch] items-start gap-1.5">
          <Info aria-hidden="true" className="text-ink-muted mt-0.5 size-3.5 shrink-0" />
          {signersLine(contract, entry)}
        </p>
      </CardBody>
      <Table
        caption={`${entry.cr}'s scenarios, as this contract asserts them`}
        className="border-hairline border-t"
      >
        <THead>
          <Th>Scenario</Th>
          <Th num>Signed in {v}</Th>
          <Th num>This contract</Th>
          <Th>Result</Th>
        </THead>
        <TBody>
          {[...changed, ...shownSame].map((s) => (
            <InheritsRow key={s.id} entry={entry} scenario={s} />
          ))}
          {(hidden.length > 0 || open) && same.length > 0 && (
            <InheritsSameBand
              hidden={hidden.map((x) => x.id)}
              more={changed.length === 0}
              open={open}
              onToggle={() => {
                setOpen((o) => !o);
              }}
            />
          )}
          {entry.left_out.map((x) => (
            <InheritsLeftOutRow
              key={x.signed_id}
              entry={entry}
              left={x}
              signed={contract.status === "signed"}
            />
          ))}
        </TBody>
      </Table>
    </Card>
  );
}
