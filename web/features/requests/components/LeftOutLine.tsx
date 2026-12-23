// The left-out note in the approve card (DESIGN.md, under the parameter list): dashed border-strong
// with Split, naming the scenarios the runs disagree on, that they aren't part of what's approved, and
// that they don't block. Nothing renders when the runs agree on every scenario.
import { Split } from "@/ui/icons";
import type { CrSimulation } from "@/features/simulate/schemas";
import { leftOut } from "../approve-generic";

export function LeftOutLine({ sim }: { sim: CrSimulation }) {
  const out = leftOut(sim);
  if (out.length === 0) return null;
  const one = out.length === 1;
  return (
    <div className="border-border-strong flex items-start gap-3 rounded-md border border-dashed p-3">
      <Split aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
      <p className="max-w-[62ch]">
        <strong className="font-semibold">
          {one ? "1 scenario" : `${String(out.length)} scenarios`} left out of the contract:{" "}
          {out.map((s) => `${s.id}, ${s.title}`).join("; ")}.
        </strong>{" "}
        The runs disagree on {one ? "it" : "them"}, so {one ? "it isn't" : "they aren't"} part of
        what&apos;s approved. Every signer sees {one ? "it" : "them"}.{" "}
        {one ? "It doesn't" : "They don't"} block approval.
      </p>
    </div>
  );
}
