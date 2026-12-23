"use client";

// Try your own's form (DESIGN.md): a labelled inline form on surface, never a dialog. A title and a
// kind (what Keep stores), then the record's fields from the schema, the proposed structure's left
// out (PROTOLAB generates those). Run in the sandbox shows "Running…" on the button only; errors are
// inline, with the first one focused. A refusal from the API (409, 422) shows above the buttons.
import { Button } from "@/ui/button";
import { Play } from "@/ui/icons";
import { Input, Label, TextField } from "@/ui/text-field";
import type { Tried, TryCopy } from "../context";
import { useSimulateView } from "../context";
import { useTryForm } from "../useTryForm";
import { KindSelect } from "./KindSelect";
import { TryError } from "./TryError";
import { TryField } from "./TryField";

export function TryRecordForm({
  copy,
  onRan,
  onCancel,
}: {
  copy: TryCopy | null;
  onRan: (tried: Omit<Tried, "n">) => void;
  onCancel: () => void;
}) {
  const { sim } = useSimulateView();
  const form = useTryForm({ copy, onRan });
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        form.submit();
      }}
      aria-labelledby="try-form-title"
      className="bg-surface border-hairline grid gap-4 rounded-md border p-4"
    >
      <p id="try-form-title">
        <strong className="font-semibold">{copy ? `A copy of ${copy.id}` : "Your record"}</strong>{" "}
        <span className="text-meta text-ink-muted">
          {copy
            ? "The original stays as it is."
            : `The fields come from the ${sim.record_schema?.entity ?? "record"} PROTOLAB defined.`}
        </span>
      </p>
      <div className="tablet:grid-cols-3 grid gap-4 sm:grid-cols-2">
        <TextField
          value={form.title}
          onChange={form.setTitle}
          autoComplete="off"
          maxLength={80}
          name="title"
        >
          <Label>Title</Label>
          <Input />
        </TextField>
        <KindSelect value={form.kind} onChange={form.setKind} />
        {form.fields.map((f) => (
          <TryField
            key={f.name}
            field={f}
            perRecord={sim.outputs.some((o) => o.currency)}
            value={form.values[f.name] ?? ""}
            error={form.errors[f.name]}
            onChange={(v) => {
              form.set(f.name, v);
            }}
          />
        ))}
      </div>
      {form.run.isError && <TryError error={form.run.error} onRetry={form.submit} />}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="secondary" isPending={form.run.isPending}>
          <Play aria-hidden="true" />
          {form.run.isPending ? "Running…" : "Run in the sandbox"}
        </Button>
        <Button variant="ghost" onPress={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
