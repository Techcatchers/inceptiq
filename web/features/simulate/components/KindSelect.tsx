// The kind a kept scenario is stored with: Normal, Boundary or Exception (ADR 0012 §4's `kind`).
import { Select } from "@/ui/select";
import type { Scenario } from "../schemas";

const KINDS: { value: Scenario["kind"]; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "boundary", label: "Boundary" },
  { value: "exception", label: "Exception" },
];

export function KindSelect({
  value,
  onChange,
}: {
  value: Scenario["kind"];
  onChange: (kind: Scenario["kind"]) => void;
}) {
  return (
    <div className="grid content-start gap-1">
      <label htmlFor="try-kind" className="text-sm font-medium">
        Kind
      </label>
      <Select
        id="try-kind"
        value={value}
        onChange={(e) => {
          onChange(KINDS.find((k) => k.value === e.target.value)?.value ?? "normal");
        }}
      >
        {KINDS.map((k) => (
          <option key={k.value} value={k.value}>
            {k.label}
          </option>
        ))}
      </Select>
    </div>
  );
}
