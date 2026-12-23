"use client";

// "From CR-1042's contract v2" (ADR 0015 §4; the approved change-this design, screen 13):
// the scenarios a signed contract asserted, run through this change's code and compared with what
// was signed. PACTIQ's mark, a code-made tally (the exception first), then one table grouped
// Changed (the not explained first), The same, Not compared and Left out; empty groups are hidden.
// One card per baseline version. The results and reasons are the API's (core/cr/prototype/inherited).
import { andList } from "@/features/requests/question-words";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Info } from "@/ui/icons";
import { Table, TGroup, Th, THead } from "@/ui/table";
import { casesOf, changedOf, type Baseline } from "../inherited";
import { InheritedLeftOutRow } from "./InheritedLeftOutRow";
import { InheritedRow } from "./InheritedRow";
import { InheritedTally } from "./InheritedTally";

const COLUMNS = 4;

/** "ERPNext · 6 signed scenarios · signed by Finance and Sales Operations". */
function metaOf(b: Baseline): string {
  const total = casesOf(b).length + b.leftOut.length;
  return [
    ...(b.systems.length ? [andList(b.systems)] : []),
    `${String(total)} signed ${total === 1 ? "scenario" : "scenarios"}`,
    b.signedBy.length ? `signed by ${andList(b.signedBy)}` : "approved by its requester alone",
  ].join(" · ");
}

/** Who signs because of these cases: its signers when a case they signed changes. */
function signersWords(b: Baseline, changes: boolean): string {
  if (!b.signedBy.length)
    return `${b.cr} was approved by its requester alone, so nobody signs for it here.`;
  const who = andList(b.signedBy);
  return changes
    ? `Because what they signed changes, ${who} sign this contract too.`
    : `Nothing ${who} signed changes, so they don't sign this one.`;
}

export function InheritedCard({ baseline: b }: { baseline: Baseline }) {
  const changed = changedOf(b);
  const v = `v${String(b.version)}`;
  return (
    <Card>
      <CardHeader>
        <AgentMark agent="PACTIQ" />
        <CardTitle id={b.anchor} tabIndex={-1}>
          From {b.name}
        </CardTitle>
        <span className="text-meta text-ink-muted ml-auto">{metaOf(b)}</span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[68ch]">
          {b.cr} signed what{" "}
          {b.systems.length
            ? `${andList(b.systems)} ${b.systems.length === 1 ? "does" : "do"}`
            : "its systems do"}{" "}
          for these records. Each one runs through this change&apos;s code in the sandbox and is
          compared with what was signed. A change that none of this request&apos;s decisions
          explains is marked for you to check.
        </p>
        <InheritedTally baseline={b} />
      </CardBody>
      <Table
        caption={`Scenarios from ${b.name}, run through this change`}
        className="border-hairline border-t"
      >
        <THead>
          <Th>Case</Th>
          <Th num>Signed in {v}</Th>
          <Th num>After this change</Th>
          <Th>Result</Th>
        </THead>
        {changed.length > 0 && (
          <TGroup title="Changed" count={changed.length} span={COLUMNS}>
            {changed.map((s) => (
              <InheritedRow key={s.id} scenario={s} />
            ))}
          </TGroup>
        )}
        {b.same.length > 0 && (
          <TGroup title="The same" count={b.same.length} span={COLUMNS}>
            {b.same.map((s) => (
              <InheritedRow key={s.id} scenario={s} />
            ))}
          </TGroup>
        )}
        {b.open.length > 0 && (
          <TGroup title="Not compared" count={b.open.length} span={COLUMNS}>
            {b.open.map((s) => (
              <InheritedRow key={s.id} scenario={s} />
            ))}
          </TGroup>
        )}
        {b.leftOut.length > 0 && (
          <TGroup title="Left out" count={b.leftOut.length} span={COLUMNS}>
            {b.leftOut.map((x) => (
              <InheritedLeftOutRow key={x.signed_id} left={x} />
            ))}
          </TGroup>
        )}
      </Table>
      <CardFooter>
        <p className="text-meta text-ink-muted flex max-w-[72ch] items-start gap-1.5">
          <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          <span>
            Every figure is from running the code; code compares it with what was signed, and no
            model judges it. {signersWords(b, changed.length > 0)}
          </span>
        </p>
      </CardFooter>
    </Card>
  );
}
