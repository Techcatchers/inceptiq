"use client";

// The threshold slider (DESIGN.md) on HeroUI's Slider (React Aria's: arrow keys,
// Home and End): a label, its live output, and a description of the approved value ("D4 says 100%").
// The value is what the person is trying; the caller formats it and asks the engine what it pays.
import {
  Label,
  SliderFill,
  SliderOutput,
  SliderRoot,
  SliderThumb,
  SliderTrack,
} from "@heroui/react";

export function ThresholdSlider({
  label,
  value,
  onChange,
  min,
  max,
  step,
  formatOptions,
  suffix = "",
  description,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step: number;
  /** How the value reads, on screen and to assistive tech: `{ style: "percent" }` for 1.1 → "110%". */
  formatOptions: Intl.NumberFormatOptions;
  /** Shown after the visible value only ("×"), where the format has no unit. */
  suffix?: string;
  description: string;
}) {
  return (
    <SliderRoot
      value={value}
      onChange={(next) => {
        onChange(Array.isArray(next) ? (next[0] ?? min) : next);
      }}
      minValue={min}
      maxValue={max}
      step={step}
      formatOptions={formatOptions}
      className="grid min-w-0 flex-1 basis-56 grid-cols-[1fr_auto] gap-x-3 gap-y-2"
    >
      <Label className="text-body text-ink font-medium after:hidden">{label}</Label>
      <SliderOutput className="text-body text-ink font-semibold tabular-nums">
        {({ state }) => `${state.getThumbValueLabel(0)}${suffix}`}
      </SliderOutput>
      <SliderTrack className="col-span-2">
        <SliderFill />
        <SliderThumb />
      </SliderTrack>
      <span className="text-meta text-ink-muted col-span-2">{description}</span>
    </SliderRoot>
  );
}
