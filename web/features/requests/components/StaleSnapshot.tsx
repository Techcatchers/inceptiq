// The approve card's first line while a contract that closed since the snapshot waits for Run again
// (ADR 0015 §3): "CR-1042 was approved since you simulated." and
// what happens next. Nothing when no contract closed since.
import { staleLine } from "../approve-generic";
import type { Cr } from "../schemas";

export function StaleSnapshot({ cr, owner }: { cr: Cr; owner: boolean }) {
  const line = staleLine(cr, owner);
  if (!line) return null;
  return (
    <p className="max-w-[62ch]">
      <strong className="font-medium">{line.lead}</strong> {line.next}
    </p>
  );
}
