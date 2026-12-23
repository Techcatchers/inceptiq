"use client";

// One system in "Systems this change touches" (DESIGN.md, touched row): three columns, two under
// 55rem, one on phones. The system with its source and role chips; what's touched, phrased from the
// counts by kind, with the change kinds and assertion count; its conformance line, with links to its
// drafts, its matrix column and its code path in the flow; or, once a later contract replaced it (ADR
// 0015 §6), where it's checked now.
import { When } from "@/features/requests/components/When";
import { CircleMinus, Code, Database, Layers } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { RoleChip } from "@/ui/role-chip";
import { cellsOf, statusLine } from "../conformance";
import { useContractView } from "../context";
import { contractHref, kindLabel, sourceLabel, sourceTitle, touchedWords } from "../helpers";
import { replacedOf } from "../inherits";
import type { ContractSystem } from "../schemas";
import { ContractLink } from "./ContractLink";
import { FLOW_CARD } from "./FlowCard";

const ICONS = { code: Code, database: Database, planning: Layers };
const LINK = "text-meta";

export function TouchedRow({ system }: { system: ContractSystem }) {
  const { contract } = useContractView();
  const Icon = ICONS[system.kind];
  const what = touchedWords(system.touched);
  const n = system.assertion_count;
  const meta = [
    ...system.change_kinds.map(kindLabel),
    `${String(n)} ${n === 1 ? "assertion" : "assertions"}`,
  ].join(" · ");
  const first = cellsOf(contract, system.id)[0];
  const drafts = contract.drafts.some((d) => d.system === system.id);
  const inFlow = contract.flow?.paths.some((p) => p.system_id === system.id);
  const by = replacedOf(contract, system.id);
  return (
    <li className="tablet:grid-cols-3 grid gap-x-6 gap-y-2 px-5 py-3 sm:grid-cols-2">
      <div className="grid content-start gap-1.5">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
          <strong className="font-semibold">{system.label}</strong>
          <span className="text-meta text-ink-muted" title={sourceTitle(system.source)}>
            {sourceLabel(system.source)}
          </span>
        </p>
        {system.roles.length > 0 && (
          <p className="flex flex-wrap gap-1">
            {system.roles.map((r) => (
              <RoleChip key={r} role={r} />
            ))}
          </p>
        )}
      </div>
      <div className="grid content-start gap-0.5">
        {what && <p>{what}</p>}
        {meta && <p className="text-meta text-ink-muted">{meta}</p>}
      </div>
      <div className="tablet:col-span-1 grid content-start gap-1 sm:col-span-2">
        {by ? (
          <>
            <p className="inline-flex items-center gap-1.5 font-medium">
              <CircleMinus aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
              Replaced by {by.cr}&apos;s contract v{by.version}
            </p>
            <p className="text-meta text-ink-muted">
              Checked there since <When at={by.at} />.{" "}
              <TextLink href={contractHref(by.cr, "conformance")} className={LINK}>
                Its conformance<span className="sr-only"> for {system.label}</span>
              </TextLink>
            </p>
          </>
        ) : (
          <p className="font-medium">{statusLine(contract, system)}</p>
        )}
        <p className="flex flex-wrap gap-x-3">
          {drafts && (
            <ContractLink tab="drafts" focus={`draft-${system.id}`} className={LINK}>
              Drafts<span className="sr-only"> for {system.label}</span>
            </ContractLink>
          )}
          {first && (
            <ContractLink
              tab="conformance"
              extra={{ cell: `${first.scenario}.${system.id}` }}
              className={LINK}
            >
              Its column<span className="sr-only"> for {system.label}</span>
            </ContractLink>
          )}
          {inFlow && (
            <ContractLink tab="overview" focus={FLOW_CARD} outline={system.id} className={LINK}>
              In the flow<span className="sr-only"> for {system.label}</span>
            </ContractLink>
          )}
        </p>
      </div>
    </li>
  );
}
