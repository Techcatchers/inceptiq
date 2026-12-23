// Impact's "Changes what CR-1042 signed" (ADR 0015 §3),
// right after What changes behind the scenes: one card per closed contract this request
// overlaps (`ImpactOut.signed`, newest first). PACTIQ's mark, the contract and when it closed, one
// line on what PROTOLAB does with it, then a row per system on one grid: the system with its roles in
// that contract, the exact
// functions or line items both cite, and in a fixed 11rem column what runs there. Under a 34rem card
// the column drops under the text, on its edge. The footer says it matches by exact reference.
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { cn } from "@/ui/cn";
import { RoleChip, type Role } from "@/ui/role-chip";
import { Code, Database, FileText, CircleMinus, Info, Layers, type LucideIcon } from "@/ui/icons";
import { OVERLAP_CELL, OVERLAP_ROW } from "../area-grid";
import type { Signed } from "../lineage-schemas";
import { andList } from "../question-words";
import { When } from "./When";

type System = Signed["systems"][number];

/** The contract's roles, as Simulate and the Contract page chip them (ui/role-chip). */
const ROLES = new Set<string>(["change_target", "consumer", "data_source", "new_structure"]);
// Note: `roles` is a string list in the API; a role the chip doesn't word yet is left out.
const isRole = (r: string): r is Role => ROLES.has(r);

const KIND_ICON: Record<NonNullable<System["kind"]>, LucideIcon> = {
  code: Code,
  planning: Layers,
  database: Database,
};

/** What runs on the system: its signed scenarios, nothing (it's only read), or not yet known. */
function runs(cases: number | null) {
  const [Icon, words, tone] =
    cases === null
      ? [FileText, "Signed scenarios run here once PROTOLAB simulates", "text-ink-muted"]
      : cases > 0
        ? [
            FileText,
            `${String(cases)} signed scenario${cases === 1 ? "" : "s"} run here`,
            "text-ink font-medium",
          ]
        : [CircleMinus, "No cases: this request only reads it", "text-ink-muted"];
  return (
    <p
      data-overlap-runs
      className={cn("text-meta flex items-start gap-1.5 text-pretty", OVERLAP_CELL, tone)}
    >
      <Icon aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      {words}
    </p>
  );
}

function systemRow(system: System) {
  const Icon = KIND_ICON[system.kind ?? "code"];
  const planning = system.kind === "planning";
  const same = planning ? "Same line item:" : "Same code:";
  // A function and its path are code; a line item and its module are names.
  const mono = planning ? undefined : "font-mono";
  return (
    <li
      key={system.system}
      data-overlap-row
      className={cn("border-hairline border-t", OVERLAP_ROW)}
    >
      <div className="col-start-1 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
        <h3 className="flex min-w-0 items-center gap-2 font-medium">
          <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
          {system.label}
        </h3>
        {system.roles.filter(isRole).map((r) => (
          <RoleChip key={r} role={r} />
        ))}
      </div>
      <ul className="text-meta text-ink-muted col-start-1 grid min-w-0 gap-0.5">
        {system.cites.map((c) => (
          <li key={c.ref} className="break-words">
            {same}{" "}
            <span translate="no" className={cn("text-ink", mono)}>
              {c.name}
            </span>{" "}
            in{" "}
            <span translate="no" className={mono}>
              {c.where}
            </span>
          </li>
        ))}
      </ul>
      {runs(system.cases)}
    </li>
  );
}

/** The body line: what this request does to the contract, and what PROTOLAB runs through it. */
function lead(signed: Signed, follows: boolean): string {
  const opening = follows
    ? `This request changes ${signed.cr}, and lands on the code its contract covers.`
    : `This request lands on code that ${signed.cr}'s contract covers.`;
  const running = signed.systems.filter((s) => s.cases !== null && s.cases > 0);
  const total = signed.cases ?? 0;
  const waiting = signed.systems.some((s) => s.cases === null);
  const runs =
    running.length > 0
      ? ` PROTOLAB runs the ${String(total)} scenario${total === 1 ? "" : "s"} ${signed.cr} signed for ${andList(running.map((s) => s.label))} through the change, to show what stays the same and what changes.`
      : waiting
        ? ` PROTOLAB runs the scenarios ${signed.cr} signed through the change once it simulates.`
        : ` This request only reads what it covers, so none of its scenarios run here.`;
  return `${opening}${runs} Nothing here blocks: it's so you see it before you approve.`;
}

export function OverlapCard({ signed, follows }: { signed: Signed; follows: boolean }) {
  return (
    <Card className="@container">
      <CardHeader>
        <AgentMark agent="PACTIQ" />
        <CardTitle className="flex-[1_1_12rem]">
          Changes what <span translate="no">{signed.cr}</span> signed
        </CardTitle>
        <span className="text-meta text-ink-muted">
          contract v{signed.version} · approved <When at={signed.closed_at} />
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch] text-pretty">{lead(signed, follows)}</p>
      </CardBody>
      <ul aria-label={`Systems ${signed.cr}'s contract covers`}>{signed.systems.map(systemRow)}</ul>
      <CardFooter>
        <p className="text-meta text-ink-muted flex items-start gap-1.5">
          <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          Found by the exact functions and line items each contract cites, not by meaning, so a
          function renamed since {signed.cr} isn&apos;t found.
        </p>
      </CardFooter>
    </Card>
  );
}
