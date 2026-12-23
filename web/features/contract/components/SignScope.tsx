// What a signature covers (DESIGN.md, Systems this change touches, compactly): "You're signing for
// changes in ERPNext, uat-db and IQ Revenue Plan", the systems that must match with no change, and
// the ones not touched.
import { Box } from "@/ui/icons";
import { useContractView } from "../context";
import { changes } from "../helpers";

export function SignScope() {
  const { contract } = useContractView();
  const targets = contract.systems.filter(changes);
  const consumers = contract.systems.filter((s) => s.roles.includes("consumer") && !changes(s));
  const untouched = contract.untouched.map((u) => u.system);
  return (
    <p className="flex items-start gap-2">
      <Box aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
      <span>
        You&apos;re signing for changes in{" "}
        {targets.map((s, i) => (
          <span key={s.id}>
            {i > 0 && (i === targets.length - 1 ? " and " : ", ")}
            <strong className="font-semibold">{s.label}</strong>
          </span>
        ))}
        .
        {consumers.length > 0 &&
          ` ${consumers.map((s) => s.label).join(", ")} must match, with no change.`}
        {untouched.length > 0 && ` Not touched: ${untouched.join(", ")}.`}
      </span>
    </p>
  );
}
