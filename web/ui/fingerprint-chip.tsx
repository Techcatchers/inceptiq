// A contract's fingerprint (the 13 Nov notes): its first 7 characters in mono on a muted chip, the full
// value in the title and copied by the button beside it, which announces "Copied".
import { CopyButton } from "./copy-button";

export function FingerprintChip({ fingerprint }: { fingerprint: string }) {
  return (
    <span
      title={fingerprint}
      className="bg-surface-muted text-mono inline-flex h-6 items-center gap-0.5 rounded-sm pl-2 font-mono font-medium"
    >
      <span translate="no">
        <span className="sr-only">Fingerprint </span>
        {fingerprint.slice(0, 7)}
      </span>
      <CopyButton text={fingerprint} label="Copy the fingerprint" />
    </span>
  );
}
