"use client";

// The boundary cases' what-if (the simulate-contract design): where the threshold sits and
// the multiplier above it. Moving them asks the engine again; it never changes the approved decision,
// and a warning says that keeping the values reopens it and resets approvals (FR-9 AC4).
import { formatPercent, formatTimes } from "@/lib/numbers";
import { Button } from "@/ui/button";
import { RotateCcw, TriangleAlert } from "@/ui/icons";
import { ThresholdSlider } from "@/ui/threshold-slider";
import type { Rules } from "../engine-schemas";
import type { Thresholds as Values } from "../useCases";

const BP = 10_000;

export function Thresholds({
  rules,
  trying,
  approved,
  onTry,
}: {
  rules: Rules;
  trying: Values;
  approved: Values;
  onTry: (values: Values) => void;
}) {
  const changed =
    trying.threshold_bp !== approved.threshold_bp ||
    trying.multiplier_bp !== approved.multiplier_bp;
  const name = rules.threshold === "cap" ? "Cap starts above" : "Accelerator starts above";
  return (
    <div className="bg-surface grid gap-3 rounded-md px-4 py-3">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <ThresholdSlider
          label={name}
          value={trying.threshold_bp / BP}
          onChange={(v) => {
            onTry({ ...trying, threshold_bp: Math.round(v * BP) });
          }}
          min={0.9}
          max={1.3}
          step={0.05}
          formatOptions={{ style: "percent" }}
          description={`of quota · approved: ${formatPercent(approved.threshold_bp)}`}
        />
        {rules.threshold === "accelerator" && (
          <ThresholdSlider
            label="Rate multiplier"
            value={trying.multiplier_bp / BP}
            onChange={(v) => {
              onTry({ ...trying, multiplier_bp: Math.round(v * BP) });
            }}
            min={1}
            max={2}
            step={0.25}
            formatOptions={{ maximumFractionDigits: 2 }}
            suffix="×"
            description={`approved: ${formatTimes(approved.multiplier_bp)}`}
          />
        )}
        <Button
          variant="ghost"
          isDisabled={!changed}
          onPress={() => {
            onTry(approved);
          }}
        >
          <RotateCcw aria-hidden="true" />
          Reset to the decision
        </Button>
      </div>
      {changed && (
        <p role="status" className="text-warning flex gap-2">
          <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            You&apos;re trying values the decision didn&apos;t approve. Keeping them reopens it with
            its owner and resets approvals.
          </span>
        </p>
      )}
    </div>
  );
}
