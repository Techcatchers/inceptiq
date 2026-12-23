"use client";

// The run summary's line for a signed contract's cases (the change-this design, screen
// 13): "8 cases from CR-1042's contract v2: 5 the same, 3 changed, and 1 of those not explained by
// this request's decisions · 1 left out. See them", one per baseline; See them moves focus to its card.
import { TextButton } from "@/ui/button";
import { FileText } from "@/ui/icons";
import { useSimulateView } from "../context";
import { baselinesOf, summaryLine } from "../inherited";

export function InheritedSummary() {
  const { sim, running } = useSimulateView();
  // While PROTOLAB runs again its card isn't shown, so neither is the line pointing to it.
  if (running) return null;
  return baselinesOf(sim).map((b) => {
    const { lead, rest } = summaryLine(b);
    return (
      <p key={b.anchor} className="text-meta text-ink-muted flex items-start gap-1.5">
        <FileText aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        <span className="max-w-[72ch]">
          <strong className="text-ink font-medium">{lead}</strong> {rest}.{" "}
          <TextButton
            className="text-meta"
            aria-label={`See the cases from ${b.name}`}
            onPress={() => {
              document.getElementById(b.anchor)?.focus();
            }}
          >
            See them
          </TextButton>
        </span>
      </p>
    );
  });
}
