"use client";

// The contract header's sign-off (ADR 0014 §4): the signature line pinned to the fingerprint, each
// department and mentioned person by name; or, when the requester's approval closed it alone, that no
// department was involved, at the CR's risk level, with each risk floor that matched no department.
import { ApprovedAlone } from "@/features/requests/components/ApprovedAlone";
import { SignatureLine } from "@/ui/signature-line";
import { useContractView } from "../context";
import { resetNote, signersOf } from "../helpers";

export function HeaderSignatures() {
  const { contract, cr, people } = useContractView();
  if (contract.approved_alone)
    return (
      <ApprovedAlone
        alone={{
          level: cr?.approved_alone?.level ?? cr?.risk?.label ?? null,
          unmatched_floors: contract.unmatched_floors,
        }}
      />
    );
  return (
    <SignatureLine
      label={`Signatures, pinned to ${contract.fingerprint.slice(0, 7)}`}
      signers={signersOf(contract, people)}
      note={
        contract.signers.length === 0
          ? "No signatures needed: no department was involved"
          : resetNote(contract)
      }
    />
  );
}
