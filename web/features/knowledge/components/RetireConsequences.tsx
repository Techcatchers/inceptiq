// What retiring does, as Retire's dialog says it (ADR 0017 §5): no more reuse; a signed contract and
// any open request that holds it keep it; it moves to Retired for everyone, with the reason.
import { Breakable } from "@/ui/breakable";
import type { KbDecision } from "../schemas";

export function RetireConsequences({ decision }: { decision: KbDecision }) {
  const d = decision.decision;
  const holders = decision.holders_open;
  return (
    <ul className="grid list-disc gap-2 pl-5">
      <li>
        It stops being reused. The next request that needs{" "}
        <code translate="no" className="text-mono font-mono">
          <Breakable text={d.key} />
        </code>{" "}
        asks {d.department?.name ?? "its department"} again.
      </li>
      {holders.length > 0 && (
        <li>
          {holders.join(", ")} {holders.length === 1 ? "keeps" : "keep"} it: a request that already
          holds a decision goes on using it.
        </li>
      )}
      <li>A signed contract keeps it: a signed contract is pinned to its decisions.</li>
      <li>
        It moves to Retired with your reason, for everyone. A retired decision isn&apos;t brought
        back: a new answer makes a new one.
      </li>
    </ul>
  );
}
