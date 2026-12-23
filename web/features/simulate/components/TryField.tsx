"use client";

// One field of Try your own, from the record schema (the design's IMPLEMENTATION.md §3): a whole
// number or an amount with inputmode numeric or decimal, a decimal with decimal, a date with the date
// field, an enum and Yes/No with a select, text as text. Labelled, autocomplete off, its error inline
// with aria-invalid. The id is `try-<name>`, so the form can focus the first error.
import { Select } from "@/ui/select";
import { FieldError, Input, Label, TextField } from "@/ui/text-field";
import { currencyOf, fieldLabel } from "../try-record";
import type { RecordField } from "../schemas";

const MODE: Partial<Record<RecordField["type"], "numeric" | "decimal">> = {
  int: "numeric",
  decimal: "decimal",
};

export function TryField({
  field: f,
  value,
  error,
  onChange,
  perRecord = false,
}: {
  field: RecordField;
  value: string;
  error: string | undefined;
  onChange: (value: string) => void;
  /** The frame keeps money in each record's own currency (PROTOLAB 0.6.5). */
  perRecord?: boolean;
}) {
  const id = `try-${f.name}`;
  const label = fieldLabel(f, perRecord);
  if (f.type === "enum" || f.type === "bool") {
    const options =
      f.type === "bool"
        ? [
            { value: "true", label: "Yes" },
            { value: "false", label: "No" },
          ]
        : (f.values ?? []).map((v) => ({ value: v, label: v }));
    return (
      <div className="grid content-start gap-1">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <Select
          id={id}
          value={value}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(e) => {
            onChange(e.target.value);
          }}
        >
          <option value="">Choose one</option>
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
        {error && (
          <span id={`${id}-error`} className="text-meta text-danger">
            {error}
          </span>
        )}
      </div>
    );
  }
  return (
    <TextField
      id={id}
      name={f.name}
      value={value}
      onChange={onChange}
      isInvalid={Boolean(error)}
      autoComplete="off"
      type={f.type === "date" ? "date" : "text"}
      inputMode={currencyOf(f) ? "decimal" : MODE[f.type]}
    >
      <Label>{label}</Label>
      <Input />
      <FieldError>{error}</FieldError>
    </TextField>
  );
}
