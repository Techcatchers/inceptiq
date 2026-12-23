"use client";

// A replaced system's cell on its old contract (ADR 0015 §6): where
// the system is checked now, since when, and that this version keeps what was signed. The replacement
// is the API's (`replaced_by`).
import { When } from "@/features/requests/components/When";
import { TextLink } from "@/ui/link";
import { useContractView } from "../context";
import { contractHref } from "../helpers";
import { replacedOf } from "../inherits";
import type { ContractSystem } from "../schemas";

export function ReplacedEvidence({ system }: { system: ContractSystem }) {
  const { contract } = useContractView();
  const by = replacedOf(contract, system.id);
  if (!by) return null;
  const v = `v${String(by.version)}`;
  return (
    <>
      <p className="max-w-[72ch]">
        {system.label} is checked against{" "}
        <TextLink href={contractHref(by.cr, "conformance")}>
          {by.cr}&apos;s contract {v}
        </TextLink>{" "}
        since <When at={by.at} />. Contract v{contract.version} keeps what was signed; it just
        isn&apos;t the contract in force for {system.label}.
      </p>
      <dl className="text-meta grid gap-x-6 gap-y-1 sm:grid-cols-[8rem_minmax(0,1fr)]">
        <dt className="text-ink-muted">Replaced by</dt>
        <dd translate="no">
          {by.cr} {v}
        </dd>
      </dl>
    </>
  );
}
