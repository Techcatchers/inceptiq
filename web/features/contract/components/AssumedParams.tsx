// Parameters the contract assumed rather than decided (ADR 0012 §5: after the one guess round, a
// still-assumed param that matters is listed "assumed, not decided"). On Overview and in the Sign
// card, so nobody signs past one unnoticed. Nothing renders when every param has a source.
import { formatValue } from "@/lib/numbers";
import { CircleHelp } from "@/ui/icons";
import { useContractView } from "../context";

export function AssumedParams() {
  const { contract } = useContractView();
  const assumed = contract.params.filter((p) => "assumed" in p.source);
  if (assumed.length === 0) return null;
  return (
    <div className="border-border-strong grid gap-1 rounded-md border border-dashed p-3">
      <p className="flex items-center gap-2 font-semibold">
        <CircleHelp aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
        {assumed.length === 1 ? "One value is" : `${String(assumed.length)} values are`} assumed,
        not decided
      </p>
      <ul className="grid gap-0.5 pl-6">
        {assumed.map((p) => (
          <li key={p.name}>
            <code translate="no" className="text-mono font-mono">
              {p.name}
            </code>{" "}
            = {formatValue(p.value)} · assumed, not decided
          </li>
        ))}
      </ul>
    </div>
  );
}
